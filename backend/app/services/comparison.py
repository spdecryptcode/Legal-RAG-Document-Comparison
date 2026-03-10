"""Module 5: Comparison & Risk Assessment Service.

Compares clauses between two contracts using embedding similarity.
Performs risk keyword matching with per-clause-type configurable thresholds.
Uses sentence-then-token diff for efficient change detection.
"""

import re
import time
from difflib import SequenceMatcher
from pathlib import Path

import structlog
import yaml
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.clause import Clause
from app.models.contract import Contract
from app.schemas.common import RiskLevel
from app.schemas.comparison import (
    ClauseMatch,
    ComparisonResponse,
    MissingClause,
    RiskAssessment,
    RiskSummary,
)
from app.clients.vector import vector_client
from app.services.embeddings import embedding_service

logger = structlog.get_logger(__name__)


def _load_risk_config() -> dict:
    """Load risk keywords and thresholds from YAML config."""
    config_path = Path(__file__).parent.parent.parent.parent / "config" / "risk_keywords.yaml"
    if config_path.exists():
        with open(config_path) as f:
            return yaml.safe_load(f) or {}
    logger.warning("risk_config_not_found", path=str(config_path))
    return {}


class ComparisonService:
    """Compare contracts and assess risk."""

    def __init__(self) -> None:
        self._risk_config = _load_risk_config()

    def _get_threshold(self, clause_type: str) -> float:
        """Get similarity threshold for a clause type from config."""
        clause_types = self._risk_config.get("clause_types", {})
        type_config = clause_types.get(clause_type, {})
        return type_config.get("similarity_threshold", 0.60)

    def _get_risk_keywords(self, clause_type: str) -> list[str]:
        """Get risk keywords for a clause type."""
        clause_types = self._risk_config.get("clause_types", {})
        type_config = clause_types.get(clause_type, {})
        return type_config.get("keywords", [])

    def _get_global_risk_keywords(self) -> dict[str, list[str]]:
        """Get global risk keywords by severity."""
        return self._risk_config.get("global_risk_keywords", {})

    async def compare_contracts(
        self,
        contract_a_id: str,
        contract_b_id: str,
        clause_types_filter: list[str] | None,
        session: AsyncSession,
    ) -> ComparisonResponse:
        """Compare two contracts clause by clause.

        1. Check for near-identical content (same document, different format)
        2. Fetch all clauses for both contracts
        3. For each clause in A, find best match in B using embeddings
        4. Identify missing clauses
        5. Run risk assessment on all clauses
        """
        start = time.monotonic()

        # ── Content-level duplicate check ────────────────────────────
        # If the two contracts have near-identical extracted text (e.g. same
        # document uploaded as PDF and DOCX), short-circuit with a "no
        # significant differences" result rather than reporting false clause-
        # level diffs caused by segmentation granularity differences.
        is_dup, dup_similarity = await self._check_content_similarity(
            contract_a_id, contract_b_id, session
        )

        # Fetch clauses
        clauses_a = await self._get_clauses(contract_a_id, clause_types_filter, session)
        clauses_b = await self._get_clauses(contract_b_id, clause_types_filter, session)

        # Fetch contract names
        a_name = await self._get_contract_name(contract_a_id, session)
        b_name = await self._get_contract_name(contract_b_id, session)

        # If documents are near-identical, return early with a clean result
        if is_dup:
            duration_ms = (time.monotonic() - start) * 1000
            logger.info(
                "contracts_are_content_duplicates",
                contract_a=contract_a_id[:8],
                contract_b=contract_b_id[:8],
                similarity=round(dup_similarity, 4),
            )
            # Pair ALL clauses from A to their best counterpart in B
            # (even though granularity may differ) and report them as
            # near-identical matches so the UI shows no false diffs.
            matched_clauses = []
            for ca in clauses_a:
                best_cb = min(
                    clauses_b,
                    key=lambda cb: abs(ca.start_char - cb.start_char),
                    default=None,
                )
                if best_cb:
                    matched_clauses.append(
                        ClauseMatch(
                            clause_a_id=ca.id,
                            clause_b_id=best_cb.id,
                            clause_type=ca.clause_type,
                            clause_a_label=ca.clause_label,
                            clause_b_label=best_cb.clause_label,
                            clause_a_text=ca.text,
                            clause_b_text=best_cb.text,
                            similarity_score=dup_similarity,
                            is_significant_change=False,
                            is_novel=False,
                            diff_summary=(
                                f"Documents are {dup_similarity:.0%} identical "
                                f"(same content, different file format)."
                            ),
                        )
                    )

            return ComparisonResponse(
                comparison_id="",
                contract_a_id=contract_a_id,
                contract_b_id=contract_b_id,
                contract_a_filename=a_name,
                contract_b_filename=b_name,
                matched_clauses=matched_clauses,
                missing_in_a=[],
                missing_in_b=[],
                risk_assessments=[],
                overall_risk_level=RiskLevel.LOW,
                overall_risk_score=0.0,
                total_clauses_compared=len(matched_clauses),
                significant_changes=0,
                processing_time_ms=round(duration_ms, 1),
            )

        # Try to get pre-computed embeddings from Qdrant (fast path)
        embeddings_a: list[list[float]] = []
        embeddings_b: list[list[float]] = []

        qdrant_available = False
        try:
            qdrant_available = vector_client.health_check()
        except Exception:
            pass

        if qdrant_available:
            embeddings_a = self._get_qdrant_vectors(clauses_a)
            embeddings_b = self._get_qdrant_vectors(clauses_b)
            if embeddings_a and embeddings_b:
                logger.info("using_qdrant_embeddings",
                            count_a=len(embeddings_a), count_b=len(embeddings_b))

        # Fallback: generate fresh embeddings if Qdrant didn't have them
        if not embeddings_a or not embeddings_b:
            try:
                texts_a = [c.text for c in clauses_a]
                texts_b = [c.text for c in clauses_b]
                embeddings_a = embedding_service.embed_batch(texts_a) if texts_a else []
                embeddings_b = embedding_service.embed_batch(texts_b) if texts_b else []
                logger.info("using_fresh_embeddings")
            except Exception as e:
                logger.warning("embedding_failed_using_text_matching", error=str(e))
                embeddings_a = []
                embeddings_b = []

        # Match clauses (uses embeddings or falls back to clause_type matching)
        if embeddings_a and embeddings_b:
            matched, unmatched_a, unmatched_b = self._match_clauses(
                clauses_a, clauses_b, embeddings_a, embeddings_b
            )
        else:
            matched, unmatched_a, unmatched_b = self._match_clauses_by_type(
                clauses_a, clauses_b
            )

        # Build response objects
        matched_clauses = [
            ClauseMatch(
                clause_a_id=m["clause_a"].id,
                clause_b_id=m["clause_b"].id,
                clause_type=m["clause_a"].clause_type,
                clause_a_label=m["clause_a"].clause_label,
                clause_b_label=m["clause_b"].clause_label,
                clause_a_text=m["clause_a"].text,
                clause_b_text=m["clause_b"].text,
                similarity_score=m["similarity"],
                is_significant_change=m["is_significant"],
                is_novel=m.get("is_novel", False),
                diff_summary=m.get("diff_summary"),
            )
            for m in matched
        ]

        missing_in_a = [
            MissingClause(
                clause_id=c.id,
                clause_type=c.clause_type,
                clause_label=c.clause_label,
                text=c.text,
                present_in="b",
                risk_level=self._missing_clause_risk(c.clause_type),
            )
            for c in unmatched_b
        ]

        missing_in_b = [
            MissingClause(
                clause_id=c.id,
                clause_type=c.clause_type,
                clause_label=c.clause_label,
                text=c.text,
                present_in="a",
                risk_level=self._missing_clause_risk(c.clause_type),
            )
            for c in unmatched_a
        ]

        # Risk assessments
        risk_assessments = []
        for clause in clauses_a + clauses_b:
            assessment = self._assess_clause_risk(clause)
            risk_assessments.append(assessment)

        # Calculate overall risk
        overall_risk_level, overall_risk_score = self._calculate_overall_risk(
            risk_assessments, missing_in_a, missing_in_b
        )

        significant_changes = sum(1 for m in matched if m["is_significant"])
        duration_ms = (time.monotonic() - start) * 1000

        return ComparisonResponse(
            comparison_id="",  # Set by caller
            contract_a_id=contract_a_id,
            contract_b_id=contract_b_id,
            contract_a_filename=a_name,
            contract_b_filename=b_name,
            matched_clauses=matched_clauses,
            missing_in_a=missing_in_a,
            missing_in_b=missing_in_b,
            risk_assessments=risk_assessments,
            overall_risk_level=overall_risk_level,
            overall_risk_score=overall_risk_score,
            total_clauses_compared=len(matched),
            significant_changes=significant_changes,
            processing_time_ms=round(duration_ms, 1),
        )

    def _get_qdrant_vectors(self, clauses: list[Clause]) -> list[list[float]]:
        """Fetch pre-computed dense vectors from Qdrant for a list of clauses.

        Returns embeddings in the same order as the input clauses.
        Returns empty list if any clause is missing from Qdrant.
        """
        if not clauses:
            return []

        clause_ids = [str(c.id) for c in clauses]
        points = vector_client.get_points_batch(clause_ids)

        if len(points) != len(clauses):
            logger.warning(
                "qdrant_missing_some_clause_vectors",
                expected=len(clauses),
                found=len(points),
            )
            return []

        # Build id -> vector map and return in original order
        vec_map = {}
        for p in points:
            dense = p.vector.get("dense") if isinstance(p.vector, dict) else None
            if dense:
                vec_map[str(p.id)] = dense

        if len(vec_map) != len(clauses):
            return []

        return [vec_map[cid] for cid in clause_ids]

    @staticmethod
    def _split_sentences(text: str) -> list[str]:
        """Split text into sentences using regex-based boundary detection."""
        # Split on period/question/exclamation followed by space+uppercase, or on newlines
        parts = re.split(r'(?<=[.!?])\s+(?=[A-Z])|(?:\r?\n)+', text.strip())
        return [s.strip() for s in parts if s.strip()]

    def _sentence_then_token_diff(self, text_a: str, text_b: str) -> str:
        """Sentence-level diff first, then token-level within changed sentences.

        5-10x faster than pure token-level diffing on long clauses because
        unchanged sentence blocks are skipped entirely.
        """
        sents_a = self._split_sentences(text_a)
        sents_b = self._split_sentences(text_b)

        # Sentence-level matching
        sm = SequenceMatcher(None, sents_a, sents_b)
        changes: list[str] = []

        for op, i1, i2, j1, j2 in sm.get_opcodes():
            if op == "equal":
                continue
            elif op == "replace":
                # Token-level diff within each replaced sentence pair
                for k in range(min(i2 - i1, j2 - j1)):
                    old_s = sents_a[i1 + k]
                    new_s = sents_b[j1 + k]
                    words_a = old_s.split()
                    words_b = new_s.split()
                    wm = SequenceMatcher(None, words_a, words_b)
                    for wop, wi1, wi2, wj1, wj2 in wm.get_opcodes():
                        if wop == "replace":
                            changes.append(
                                f"Changed: \"{' '.join(words_a[wi1:wi2])}\" → "
                                f"\"{' '.join(words_b[wj1:wj2])}\""
                            )
                        elif wop == "delete":
                            changes.append(f"Removed: \"{' '.join(words_a[wi1:wi2])}\"")
                        elif wop == "insert":
                            changes.append(f"Added: \"{' '.join(words_b[wj1:wj2])}\"")
                # Handle extra sentences on either side
                for k in range(min(i2 - i1, j2 - j1), i2 - i1):
                    changes.append(f"Removed sentence: \"{sents_a[i1 + k][:80]}...\"")
                for k in range(min(i2 - i1, j2 - j1), j2 - j1):
                    changes.append(f"Added sentence: \"{sents_b[j1 + k][:80]}...\"")
            elif op == "delete":
                for k in range(i1, i2):
                    changes.append(f"Removed: \"{sents_a[k][:80]}...\"")
            elif op == "insert":
                for k in range(j1, j2):
                    changes.append(f"Added: \"{sents_b[k][:80]}...\"")

        if not changes:
            return "No substantive differences"
        return "; ".join(changes[:5]) + (f" (+{len(changes) - 5} more)" if len(changes) > 5 else "")

    def _match_clauses(
        self,
        clauses_a: list[Clause],
        clauses_b: list[Clause],
        embeddings_a: list[list[float]],
        embeddings_b: list[list[float]],
    ) -> tuple[list[dict], list[Clause], list[Clause]]:
        """Match clauses from A to B using cosine similarity."""
        import numpy as np
        from app.config import settings as _settings

        matched = []
        matched_b_ids = set()
        novelty_threshold = _settings.novelty_threshold

        emb_a = np.array(embeddings_a) if embeddings_a else np.array([])
        emb_b = np.array(embeddings_b) if embeddings_b else np.array([])

        if emb_a.size == 0 or emb_b.size == 0:
            return [], list(clauses_a), list(clauses_b)

        # Compute similarity matrix
        sim_matrix = np.dot(emb_a, emb_b.T)

        for i, clause_a in enumerate(clauses_a):
            best_j = int(np.argmax(sim_matrix[i]))
            best_sim = float(sim_matrix[i, best_j])
            threshold = self._get_threshold(clause_a.clause_type)

            if best_sim >= threshold and best_j not in matched_b_ids:
                is_significant = best_sim < 0.95  # Not near-identical

                # Use sentence-then-token diff for change summary
                diff_summary = self._sentence_then_token_diff(
                    clause_a.text, clauses_b[best_j].text
                ) if is_significant else f"Similarity: {best_sim:.1%} — near-identical"

                matched.append({
                    "clause_a": clause_a,
                    "clause_b": clauses_b[best_j],
                    "similarity": round(best_sim, 4),
                    "is_significant": is_significant,
                    "diff_summary": diff_summary,
                    # Novelty detection: flag if best match is below novelty threshold
                    "is_novel": best_sim < novelty_threshold,
                })
                matched_b_ids.add(best_j)

        unmatched_a = [
            c for i, c in enumerate(clauses_a)
            if not any(m["clause_a"].id == c.id for m in matched)
        ]
        unmatched_b = [
            c for i, c in enumerate(clauses_b)
            if i not in matched_b_ids
        ]

        return matched, unmatched_a, unmatched_b

    def _match_clauses_by_type(
        self,
        clauses_a: list[Clause],
        clauses_b: list[Clause],
    ) -> tuple[list[dict], list[Clause], list[Clause]]:
        """Fallback: match clauses by clause_type + simple text similarity.

        Used when embedding model is not available.
        """
        from difflib import SequenceMatcher

        matched = []
        matched_b_ids: set[int] = set()

        # Group B clauses by type for faster lookup
        b_by_type: dict[str, list[tuple[int, Clause]]] = {}
        for i, c in enumerate(clauses_b):
            b_by_type.setdefault(c.clause_type, []).append((i, c))

        for clause_a in clauses_a:
            candidates = b_by_type.get(clause_a.clause_type, [])
            best_j = -1
            best_sim = 0.0
            best_clause_b = None

            for j, clause_b in candidates:
                if j in matched_b_ids:
                    continue
                # Use SequenceMatcher for text similarity
                sim = SequenceMatcher(
                    None,
                    clause_a.text[:1000],
                    clause_b.text[:1000],
                ).ratio()
                if sim > best_sim:
                    best_sim = sim
                    best_j = j
                    best_clause_b = clause_b

            if best_clause_b and best_sim >= 0.3:
                is_significant = best_sim < 0.85
                matched.append({
                    "clause_a": clause_a,
                    "clause_b": best_clause_b,
                    "similarity": round(best_sim, 4),
                    "is_significant": is_significant,
                    "diff_summary": (
                        f"Text similarity: {best_sim:.1%}"
                        + (" — significant differences detected" if is_significant else "")
                    ),
                })
                matched_b_ids.add(best_j)

        unmatched_a = [
            c for c in clauses_a
            if not any(m["clause_a"].id == c.id for m in matched)
        ]
        unmatched_b = [
            c for i, c in enumerate(clauses_b)
            if i not in matched_b_ids
        ]

        return matched, unmatched_a, unmatched_b

    def _assess_clause_risk(self, clause: Clause) -> RiskAssessment:
        """Assess risk for a single clause using keyword matching."""
        text_lower = clause.text.lower()
        found_keywords = []
        risk_factors = []

        # Check clause-type-specific keywords
        type_keywords = self._get_risk_keywords(clause.clause_type)
        for keyword in type_keywords:
            if keyword.lower() in text_lower:
                found_keywords.append(keyword)

        # Check global risk keywords
        global_keywords = self._get_global_risk_keywords()
        for severity, keywords in global_keywords.items():
            for keyword in keywords:
                if keyword.lower() in text_lower:
                    found_keywords.append(keyword)
                    risk_factors.append(f"{severity}: '{keyword}'")

        # Determine risk level and score
        risk_score = min(len(found_keywords) * 0.15, 1.0)

        if risk_score >= 0.7:
            risk_level = RiskLevel.CRITICAL
        elif risk_score >= 0.5:
            risk_level = RiskLevel.HIGH
        elif risk_score >= 0.3:
            risk_level = RiskLevel.MEDIUM
        elif risk_score > 0:
            risk_level = RiskLevel.LOW
        else:
            risk_level = RiskLevel.INFO

        return RiskAssessment(
            clause_type=clause.clause_type,
            risk_level=risk_level,
            risk_score=round(risk_score, 3),
            risk_factors=risk_factors or ["No notable risk factors"],
            keywords_found=found_keywords,
            recommendation=self._generate_recommendation(
                clause.clause_type, risk_level, found_keywords
            ),
        )

    def _missing_clause_risk(self, clause_type: str) -> RiskLevel:
        """Get risk level for a missing clause type."""
        missing_config = self._risk_config.get("missing_clause_risk", {})
        level = missing_config.get(clause_type, "low")
        return RiskLevel(level)

    def _calculate_overall_risk(
        self,
        assessments: list[RiskAssessment],
        missing_a: list[MissingClause],
        missing_b: list[MissingClause],
    ) -> tuple[RiskLevel, float]:
        """Calculate overall risk from individual assessments and missing clauses."""
        if not assessments and not missing_a and not missing_b:
            return RiskLevel.INFO, 0.0

        scores = [a.risk_score for a in assessments]

        # Missing clauses add to risk
        for m in missing_a + missing_b:
            risk_map = {"critical": 1.0, "high": 0.7, "medium": 0.4, "low": 0.2}
            scores.append(risk_map.get(m.risk_level, 0.1))

        avg_score = sum(scores) / len(scores) if scores else 0.0
        max_score = max(scores) if scores else 0.0

        # Overall is weighted: 60% max, 40% average
        overall = 0.6 * max_score + 0.4 * avg_score

        if overall >= 0.7:
            return RiskLevel.CRITICAL, round(overall, 3)
        elif overall >= 0.5:
            return RiskLevel.HIGH, round(overall, 3)
        elif overall >= 0.3:
            return RiskLevel.MEDIUM, round(overall, 3)
        elif overall > 0:
            return RiskLevel.LOW, round(overall, 3)
        return RiskLevel.INFO, 0.0

    def _generate_recommendation(
        self, clause_type: str, risk_level: RiskLevel, keywords: list[str]
    ) -> str:
        """Generate a brief recommendation based on risk."""
        if risk_level in (RiskLevel.CRITICAL, RiskLevel.HIGH):
            return (
                f"Review this {clause_type.replace('_', ' ')} clause carefully. "
                f"High-risk language detected: {', '.join(keywords[:3])}. "
                "Consider negotiating more balanced terms."
            )
        elif risk_level == RiskLevel.MEDIUM:
            return (
                f"This {clause_type.replace('_', ' ')} clause contains some "
                "risk language that should be reviewed."
            )
        return "No significant risk concerns detected."

    async def get_risk_summary(
        self, contract_id: str, session: AsyncSession
    ) -> RiskSummary:
        """Get risk summary for a single contract."""
        clauses = await self._get_clauses(contract_id, None, session)
        name = await self._get_contract_name(contract_id, session)

        assessments = [self._assess_clause_risk(c) for c in clauses]

        # Count by level
        counts = {"critical": 0, "high": 0, "medium": 0, "low": 0}
        for a in assessments:
            if a.risk_level.value in counts:
                counts[a.risk_level.value] += 1

        overall_level, overall_score = self._calculate_overall_risk(
            assessments, [], []
        )

        return RiskSummary(
            contract_id=contract_id,
            contract_filename=name,
            overall_risk_level=overall_level,
            overall_risk_score=overall_score,
            clause_risks=assessments,
            critical_count=counts["critical"],
            high_count=counts["high"],
            medium_count=counts["medium"],
            low_count=counts["low"],
        )

    async def _get_clauses(
        self,
        contract_id: str,
        clause_types: list[str] | None,
        session: AsyncSession,
    ) -> list[Clause]:
        """Fetch clauses for a contract."""
        query = select(Clause).where(Clause.contract_id == contract_id)
        if clause_types:
            query = query.where(Clause.clause_type.in_(clause_types))
        query = query.order_by(Clause.start_char)
        result = await session.execute(query)
        return list(result.scalars().all())

    async def _get_contract_name(
        self, contract_id: str, session: AsyncSession
    ) -> str:
        """Get contract filename."""
        result = await session.execute(
            select(Contract.filename).where(Contract.id == contract_id)
        )
        return result.scalar() or "Unknown"

    # ── Content-level duplicate threshold ────────────────────────────
    _CONTENT_DUP_THRESHOLD = 0.95  # ≥ 95% text overlap → same document

    async def _check_content_similarity(
        self,
        contract_a_id: str,
        contract_b_id: str,
        session: AsyncSession,
    ) -> tuple[bool, float]:
        """Check whether two contracts have near-identical extracted text.

        Returns (is_duplicate, similarity_ratio).  Uses a fast two-stage
        approach: first compare content hashes (instant), then fall back to
        SequenceMatcher on normalised text samples.
        """
        result = await session.execute(
            select(
                Contract.content_hash,
                Contract.extracted_text,
            ).where(Contract.id.in_([contract_a_id, contract_b_id]))
        )
        rows = {str(r[0]): r for r in result.all()}
        # rows is now hash→(hash, text) — but we need id→(hash, text)
        # re-query with id mapping
        result2 = await session.execute(
            select(
                Contract.id,
                Contract.content_hash,
                Contract.extracted_text,
            ).where(Contract.id.in_([contract_a_id, contract_b_id]))
        )
        id_map = {str(r[0]): (r[1], r[2]) for r in result2.all()}

        if len(id_map) < 2:
            return False, 0.0

        hash_a, text_a = id_map.get(contract_a_id, (None, None))
        hash_b, text_b = id_map.get(contract_b_id, (None, None))

        # Stage 1: exact hash match (file bytes are identical)
        if hash_a and hash_b and hash_a == hash_b:
            return True, 1.0

        # Stage 2: normalised text comparison
        if not text_a or not text_b:
            return False, 0.0

        # Normalise whitespace for comparison
        norm_a = re.sub(r"\s+", " ", text_a).strip()
        norm_b = re.sub(r"\s+", " ", text_b).strip()

        # Quick length check — if lengths differ by >20%, not duplicates
        len_ratio = min(len(norm_a), len(norm_b)) / max(len(norm_a), len(norm_b))
        if len_ratio < 0.8:
            return False, len_ratio

        # Compare a sample (first 5000 chars) for speed
        sample_len = 5000
        ratio = SequenceMatcher(
            None, norm_a[:sample_len], norm_b[:sample_len]
        ).ratio()

        return ratio >= self._CONTENT_DUP_THRESHOLD, ratio


# Singleton
comparison_service = ComparisonService()
