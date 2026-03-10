"""Module 6: Redlining & Export Service.

Generates LLM-powered redline suggestions, produces diff HTML,
and exports to DOCX/PDF/JSON/HTML.
"""

import html
import json
import time
import uuid
from difflib import SequenceMatcher
from io import BytesIO

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.clients.llm import llm_client
from app.clients.storage import storage_client
from app.clients.vector import vector_client
from app.models.clause import Clause
from app.models.comparison import Redline as RedlineModel
from app.models.contract import Contract
from app.schemas.common import RiskLevel
from app.schemas.redline import (
    ExportFormat,
    ExportResponse,
    RedlineChange,
    RedlineChangeType,
    RedlineResponse,
)
from app.services.comparison import comparison_service
from app.services.retrieval import retrieval_service

logger = structlog.get_logger(__name__)

REDLINE_SYSTEM_PROMPT = """\
You are a senior contract attorney performing redline review. Your task is to compare \
clause pairs from two contracts (A and B) and produce precise, actionable redline suggestions.

## ANALYSIS STEPS
For each clause pair, follow these steps in order:
1. IDENTIFY the clause type and its legal purpose.
2. DIFF the substantive differences between A and B — ignore whitespace, numbering, and formatting.
3. ASSESS RISK: flag language that is overly broad, one-sided, missing standard protections, \
or introduces unusual obligations. Rate risk as high/medium/low.
4. CHECK PRECEDENT: if precedent clauses from the corpus are provided, compare both A and B \
against the precedent. Prefer language that aligns with established market-standard wording.
5. SUGGEST CHANGES: propose specific text edits to A. Each change must quote the exact \
original_text substring being replaced and provide the full suggested_text replacement.

## CHANGE GUIDELINES
- Only suggest changes for SUBSTANTIVE legal differences (obligations, rights, risk allocation, scope).
- Do NOT suggest changes for formatting, numbering, defined-term casing, or minor phrasing that does not alter meaning.
- Each change should be a specific, minimal text replacement — not the entire clause.
- When precedent is available, prefer aligning with precedent language and cite it \
(e.g. "Aligns with standard termination language in [contract name]").
- Set precedent_based=true only when the suggestion directly draws from a provided precedent clause.
- confidence: 0.9+ when precedent supports the change, 0.7-0.9 for clear legal improvements, \
0.5-0.7 when the change is a judgment call.

## OUTPUT FORMAT
Respond with ONLY valid JSON (no markdown fences, no commentary):
{
  "pairs": [
    {
      "pair_id": 1,
      "changes": [
        {
          "original_text": "exact substring from clause A being changed",
          "suggested_text": "replacement text",
          "justification": "1-2 sentence legal rationale. Cite precedent contract name if applicable.",
          "change_type": "modification",
          "confidence": 0.85,
          "risk_indicator": "medium",
          "precedent_based": false
        }
      ],
      "assessment": "One-sentence summary of the overall risk posture difference between A and B."
    }
  ]
}

change_type must be one of: "modification", "addition", "deletion".
risk_indicator must be one of: "high", "medium", "low".
If the clauses are substantively equivalent, return an empty changes array with assessment noting no material differences."""


class RedliningService:
    """Generate redline suggestions and export results."""

    async def generate_redlines(
        self,
        comparison_id: str,
        contract_a_id: str,
        contract_b_id: str,
        focus_clause_types: list[str] | None,
        session: AsyncSession,
        redline_id: str | None = None,
    ) -> RedlineResponse:
        """Generate redline suggestions using LLM for a comparison."""
        start = time.monotonic()

        # Get clauses from both contracts
        clauses_a = await self._get_clauses(contract_a_id, focus_clause_types, session)
        clauses_b = await self._get_clauses(contract_b_id, focus_clause_types, session)

        # Create clause pairs by type
        pairs = self._pair_clauses_by_type(clauses_a, clauses_b)

        # Fetch precedent clauses from the corpus for each pair
        exclude_ids = [contract_a_id, contract_b_id]
        for pair in pairs:
            pair["precedent"] = await self._fetch_precedent_for_pair(
                pair, exclude_ids, session
            )
        logger.info(
            "precedent_fetched",
            pairs_with_precedent=sum(1 for p in pairs if p.get("precedent")),
            total_pairs=len(pairs),
        )

        all_changes: list[RedlineChange] = []
        overall_assessments: list[str] = []

        # Process pairs in batches through LLM
        BATCH_SIZE = 3
        batches = [
            pairs[i:i + BATCH_SIZE]
            for i in range(0, len(pairs), BATCH_SIZE)
        ]
        logger.info("redline_batches", num_batches=len(batches), batch_size=BATCH_SIZE)

        for batch in batches:
            try:
                changes, assessments = await self._generate_batch_redlines(batch)
                all_changes.extend(changes)
                overall_assessments.extend(assessments)
            except Exception:
                logger.exception(
                    "redline_batch_failed",
                    clause_types=[p.get("clause_type") for p in batch],
                )

        # Compute statistics
        additions = sum(1 for c in all_changes if c.change_type == RedlineChangeType.ADDITION)
        deletions = sum(1 for c in all_changes if c.change_type == RedlineChangeType.DELETION)
        modifications = sum(1 for c in all_changes if c.change_type == RedlineChangeType.MODIFICATION)
        overall_risk = self._compute_overall_risk(all_changes)

        # Save redline to DB (update existing or create new)
        if redline_id:
            # Update the pre-created record
            from sqlalchemy import update
            await session.execute(
                update(RedlineModel)
                .where(RedlineModel.id == redline_id)
                .values(
                    changes_json=[c.model_dump() for c in all_changes],
                    total_changes=len(all_changes),
                    additions=additions,
                    deletions=deletions,
                    modifications=modifications,
                    overall_risk_level=overall_risk.value,
                    status="completed",
                )
            )
            final_id = redline_id
        else:
            redline = RedlineModel(
                id=str(uuid.uuid4()),
                comparison_id=comparison_id,
                contract_a_id=contract_a_id,
                contract_b_id=contract_b_id,
                changes_json=[c.model_dump() for c in all_changes],
                total_changes=len(all_changes),
                additions=additions,
                deletions=deletions,
                modifications=modifications,
                overall_risk_level=overall_risk.value,
                status="completed",
            )
            session.add(redline)
            await session.flush()
            final_id = redline.id

        duration_ms = (time.monotonic() - start) * 1000

        a_name = await self._get_contract_name(contract_a_id, session)
        b_name = await self._get_contract_name(contract_b_id, session)

        return RedlineResponse(
            redline_id=final_id,
            comparison_id=comparison_id,
            contract_a_id=contract_a_id,
            contract_b_id=contract_b_id,
            contract_a_filename=a_name,
            contract_b_filename=b_name,
            changes=all_changes,
            total_changes=len(all_changes),
            additions=additions,
            deletions=deletions,
            modifications=modifications,
            overall_risk_level=overall_risk,
            overall_assessment=" | ".join(overall_assessments) or "No significant changes.",
            processing_time_ms=round(duration_ms, 1),
        )

    async def _generate_batch_redlines(
        self,
        batch: list[dict],
    ) -> tuple[list[RedlineChange], list[str]]:
        """Generate redlines for a batch of clause pairs in one LLM call."""
        # Build multi-pair prompt with precedent context
        sections = []
        for i, pair in enumerate(batch, 1):
            ca, cb = pair["clause_a"], pair["clause_b"]
            sim = pair.get("similarity", 0.0)
            lines = [
                f"=== PAIR {i}: {ca.clause_type.upper()} (similarity: {sim:.0%}) ===",
                f"CLAUSE A [{ca.clause_label}]:",
                ca.text[:800],
                f"\nCLAUSE B [{cb.clause_label}]:",
                cb.text[:800],
            ]
            # Include precedent clauses when available
            precedent = pair.get("precedent", [])
            if precedent:
                lines.append(
                    f"\nPRECEDENT ({len(precedent)} similar clauses from other contracts):"
                )
                for pi, prec in enumerate(precedent, 1):
                    lines.append(
                        f"  [{pi}] {prec['contract']} (score: {prec['score']:.2f}): "
                        f"{prec['text'][:400]}"
                    )
            sections.append("\n".join(lines))

        user_prompt = (
            f"Analyze {len(batch)} clause pair(s) below. "
            f"For each pair, identify substantive legal differences between A and B, "
            f"assess risk, and suggest specific redline edits to A.\n"
            f"Where precedent clauses are provided, use them as the baseline for "
            f"standard market language and cite them in your justification.\n"
            f"Return your analysis as JSON matching the schema in your instructions.\n\n"
            + "\n\n".join(sections)
        )

        # Scale max_tokens by batch size (each pair needs ~300 tokens of output)
        result = await llm_client.generate_json(
            prompt=user_prompt,
            system_prompt=REDLINE_SYSTEM_PROMPT,
            max_tokens=512 * len(batch),
        )

        logger.info("batch_llm_response_keys", keys=list(result.keys()),
                     num_pairs_in_batch=len(batch))

        changes: list[RedlineChange] = []
        assessments: list[str] = []

        # Handle both batched and single-pair response formats
        pair_results = result.get("pairs", [])
        if not pair_results and result.get("changes"):
            # LLM returned flat format — treat as single pair result
            pair_results = [{"pair_id": 1, "changes": result["changes"],
                             "assessment": result.get("overall_assessment", "")}]

        for pr in pair_results:
            pair_idx = int(pr.get("pair_id", 1)) - 1
            if pair_idx < 0 or pair_idx >= len(batch):
                pair_idx = 0
            pair = batch[pair_idx]
            ca = pair["clause_a"]
            cb = pair["clause_b"]
            assessment = pr.get("assessment", "")
            if assessment:
                assessments.append(assessment)

            for cd in pr.get("changes", []):
                # Normalize change_type from LLM (may return 'modification|addition', 'no change', etc.)
                ct_raw = cd.get("change_type", "modification")
                if "|" in ct_raw:
                    ct_raw = ct_raw.split("|")[0].strip()
                ct_raw = ct_raw.lower().strip().replace(" ", "_")
                if ct_raw not in ("addition", "deletion", "modification", "no_change"):
                    ct_raw = "modification"
                # Skip no-change entries
                if ct_raw == "no_change":
                    continue

                changes.append(
                    RedlineChange(
                        clause_type=ca.clause_type,
                        clause_label=ca.clause_label,
                        original_text=cd.get("original_text", ""),
                        suggested_text=cd.get("suggested_text", ""),
                        justification=cd.get("justification", ""),
                        change_type=ct_raw,
                        confidence=min(1.0, max(0.0, float(cd.get("confidence", 0.5)))),
                        risk_level=self._parse_risk(cd.get("risk_indicator", "low")),
                        source_clause_id=ca.id,
                        target_clause_id=cb.id,
                    )
                )

        return changes, assessments

    async def _fetch_precedent_for_pair(
        self,
        pair: dict,
        exclude_contract_ids: list[str],
        session: AsyncSession,
    ) -> list[dict]:
        """Fetch precedent clauses from the corpus for a clause pair.

        Searches Qdrant for similar clauses from contracts other than the two
        being compared, providing historical context for the LLM.
        """
        precedent: list[dict] = []
        try:
            clause_a = pair["clause_a"]
            results = await retrieval_service.search(
                query=clause_a.text[:500],
                top_k=5,
                clause_type=(
                    clause_a.clause_type
                    if clause_a.clause_type != "unknown"
                    else None
                ),
                score_threshold=0.5,
                session=session,
            )
            for r in results:
                if r.contract_id not in exclude_contract_ids:
                    precedent.append({
                        "text": r.text[:500],
                        "clause_type": r.clause_type,
                        "contract": r.contract_filename,
                        "score": r.score,
                    })
                if len(precedent) >= 2:
                    break
        except Exception:
            logger.debug(
                "precedent_fetch_failed",
                clause_type=pair.get("clause_type"),
            )
        return precedent

    def _pair_clauses_by_type(
        self,
        clauses_a: list[Clause],
        clauses_b: list[Clause],
    ) -> list[dict]:
        """Pair clauses from A and B using Qdrant vector similarity.

        Fast path: fetch pre-computed embeddings from Qdrant and use cosine
        similarity to find the best match for each clause in A among clauses
        in B. Falls back to clause_type + SequenceMatcher if Qdrant is
        unavailable or vectors are missing.
        """
        MAX_PAIRS = 15
        SIMILARITY_THRESHOLD = 0.92  # Skip pairs that are >92% identical (cosine)

        # Try Qdrant-based matching first
        qdrant_ok = False
        try:
            qdrant_ok = vector_client.health_check()
        except Exception:
            pass

        if qdrant_ok:
            pairs = self._pair_clauses_by_vector(
                clauses_a, clauses_b, MAX_PAIRS, SIMILARITY_THRESHOLD
            )
            if pairs is not None:
                return pairs

        # Fallback: type-based positional matching with SequenceMatcher
        return self._pair_clauses_by_text(
            clauses_a, clauses_b, MAX_PAIRS, SIMILARITY_THRESHOLD
        )

    def _pair_clauses_by_vector(
        self,
        clauses_a: list[Clause],
        clauses_b: list[Clause],
        max_pairs: int,
        skip_threshold: float,
    ) -> list[dict] | None:
        """Pair clauses using Qdrant-stored embeddings (fast semantic matching).

        Returns None if vectors are not available (triggers fallback).
        """
        import numpy as np

        ids_a = [str(c.id) for c in clauses_a]
        ids_b = [str(c.id) for c in clauses_b]

        points_a = vector_client.get_points_batch(ids_a)
        points_b = vector_client.get_points_batch(ids_b)

        if len(points_a) != len(clauses_a) or len(points_b) != len(clauses_b):
            logger.warning("qdrant_vectors_incomplete_for_redline_pairing",
                           expected_a=len(clauses_a), got_a=len(points_a),
                           expected_b=len(clauses_b), got_b=len(points_b))
            return None  # trigger fallback

        # Build id -> vector maps
        vec_a = {}
        for p in points_a:
            dense = p.vector.get("dense") if isinstance(p.vector, dict) else None
            if dense:
                vec_a[str(p.id)] = dense
        vec_b = {}
        for p in points_b:
            dense = p.vector.get("dense") if isinstance(p.vector, dict) else None
            if dense:
                vec_b[str(p.id)] = dense

        if len(vec_a) != len(clauses_a) or len(vec_b) != len(clauses_b):
            return None

        # Build ordered embedding matrices
        emb_a = np.array([vec_a[cid] for cid in ids_a])
        emb_b = np.array([vec_b[cid] for cid in ids_b])

        # Cosine similarity matrix (embeddings are already L2-normalized by BGE)
        sim_matrix = np.dot(emb_a, emb_b.T)

        pairs = []
        matched_b = set()
        skipped = 0

        # Greedy best-match: for each clause in A, find best unmatched in B
        for i, clause_a in enumerate(clauses_a):
            if len(pairs) >= max_pairs:
                break
            sims = sim_matrix[i].copy()
            # Mask already-matched B indices
            for j in matched_b:
                sims[j] = -1.0
            best_j = int(np.argmax(sims))
            best_sim = float(sims[best_j])

            if best_sim < 0.3:
                continue  # No reasonable match

            if best_sim >= skip_threshold:
                skipped += 1
                continue  # Near-identical, no LLM needed

            matched_b.add(best_j)
            pairs.append({
                "clause_type": clause_a.clause_type,
                "clause_a": clause_a,
                "clause_b": clauses_b[best_j],
                "similarity": round(best_sim, 3),
            })

        logger.info("clause_pairs_created_via_qdrant",
                     total_pairs=len(pairs), skipped_similar=skipped,
                     types=[p["clause_type"] for p in pairs])
        return pairs

    def _pair_clauses_by_text(
        self,
        clauses_a: list[Clause],
        clauses_b: list[Clause],
        max_pairs: int,
        skip_threshold: float,
    ) -> list[dict]:
        """Fallback: pair clauses by clause_type + SequenceMatcher text similarity."""
        type_to_a: dict[str, list[Clause]] = {}
        for c in clauses_a:
            type_to_a.setdefault(c.clause_type, []).append(c)

        type_to_b: dict[str, list[Clause]] = {}
        for c in clauses_b:
            type_to_b.setdefault(c.clause_type, []).append(c)

        pairs = []
        known_types = sorted([ct for ct in type_to_a if ct != "unknown"])
        all_types = known_types + (["unknown"] if "unknown" in type_to_a else [])

        skipped = 0
        for clause_type in all_types:
            a_list = type_to_a[clause_type]
            b_list = type_to_b.get(clause_type, [])
            for i, clause_a in enumerate(a_list):
                if i < len(b_list) and len(pairs) < max_pairs:
                    sim = SequenceMatcher(
                        None, clause_a.text[:500], b_list[i].text[:500]
                    ).ratio()
                    if sim >= skip_threshold:
                        skipped += 1
                        continue
                    pairs.append({
                        "clause_type": clause_type,
                        "clause_a": clause_a,
                        "clause_b": b_list[i],
                        "similarity": round(sim, 3),
                    })
            if len(pairs) >= max_pairs:
                break

        logger.info("clause_pairs_created_via_text",
                     total_pairs=len(pairs), skipped_similar=skipped,
                     types=[p["clause_type"] for p in pairs])
        return pairs

    async def export_redline(
        self,
        redline_id: str,
        export_format: ExportFormat,
        session: AsyncSession,
    ) -> ExportResponse:
        """Export redline results to the requested format."""
        redline = await session.get(RedlineModel, redline_id)
        if not redline:
            from app.utils.exceptions import ExportError
            raise ExportError(f"Redline {redline_id} not found")

        a_name = await self._get_contract_name(redline.contract_a_id, session)
        b_name = await self._get_contract_name(redline.contract_b_id, session)

        if export_format == ExportFormat.JSON:
            content, content_type = self._export_json(redline, a_name, b_name)
            ext = "json"
        elif export_format == ExportFormat.HTML:
            content, content_type = self._export_html(redline, a_name, b_name)
            ext = "html"
        elif export_format == ExportFormat.DOCX:
            content, content_type = self._export_docx(redline, a_name, b_name)
            ext = "docx"
        elif export_format == ExportFormat.PDF:
            content, content_type = self._export_pdf_html(redline, a_name, b_name)
            ext = "html"  # PDF rendered client-side from HTML
        else:
            content, content_type = self._export_json(redline, a_name, b_name)
            ext = "json"

        # Upload to MinIO
        filename = f"redline_{redline_id[:8]}.{ext}"
        object_key = f"exports/{redline_id}/{filename}"

        await storage_client.upload_file(
            bucket="exports",
            key=object_key,
            data=content,
            content_type=content_type,
        )

        download_url = await storage_client.get_presigned_url(
            bucket="exports",
            key=object_key,
            expires_in=3600,
        )

        return ExportResponse(
            export_id=str(uuid.uuid4()),
            redline_id=redline_id,
            format=export_format,
            download_url=download_url,
            filename=filename,
        )

    async def export_redline_local(
        self,
        redline_id: str,
        export_format: ExportFormat,
        session: AsyncSession,
    ) -> tuple[bytes, str, str]:
        """Export redline results — returns (content_bytes, content_type, extension)."""
        redline = await session.get(RedlineModel, redline_id)
        if not redline:
            from app.utils.exceptions import ExportError
            raise ExportError(f"Redline {redline_id} not found")

        a_name = await self._get_contract_name(redline.contract_a_id, session)
        b_name = await self._get_contract_name(redline.contract_b_id, session)

        if export_format == ExportFormat.JSON:
            content, content_type = self._export_json(redline, a_name, b_name)
            ext = "json"
        elif export_format == ExportFormat.HTML:
            content, content_type = self._export_html(redline, a_name, b_name)
            ext = "html"
        elif export_format == ExportFormat.DOCX:
            content, content_type = self._export_docx(redline, a_name, b_name)
            ext = "docx"
        elif export_format == ExportFormat.PDF:
            content, content_type = self._export_pdf_html(redline, a_name, b_name)
            ext = "html"
        else:
            content, content_type = self._export_json(redline, a_name, b_name)
            ext = "json"

        return content, content_type, ext

    # ── Export formatters ───────────────────────────────────────────

    def _export_json(
        self, redline: RedlineModel, a_name: str, b_name: str
    ) -> tuple[bytes, str]:
        """Export as JSON."""
        data = {
            "redline_id": redline.id,
            "comparison_id": redline.comparison_id,
            "contract_a": {"id": redline.contract_a_id, "filename": a_name},
            "contract_b": {"id": redline.contract_b_id, "filename": b_name},
            "total_changes": redline.total_changes,
            "changes": redline.changes_json,
        }
        content = json.dumps(data, indent=2, default=str).encode("utf-8")
        return content, "application/json"

    def _export_html(
        self, redline: RedlineModel, a_name: str, b_name: str
    ) -> tuple[bytes, str]:
        """Export as styled HTML with redline markup."""
        changes = redline.changes_json or []

        rows = ""
        for i, change in enumerate(changes, 1):
            original = html.escape(change.get("original_text", ""))
            suggested = html.escape(change.get("suggested_text", ""))
            justification = html.escape(change.get("justification", ""))
            change_type = change.get("change_type", "modification")
            confidence = change.get("confidence", 0.0)
            risk = change.get("risk_level", "low")

            risk_color = {"critical": "#dc2626", "high": "#ea580c", "medium": "#ca8a04", "low": "#16a34a"}.get(risk, "#6b7280")

            rows += f"""
            <tr>
                <td>{i}</td>
                <td>{change.get("clause_type", "")}</td>
                <td><span style="text-decoration:line-through;color:#dc2626">{original}</span></td>
                <td><span style="color:#16a34a;font-weight:bold">{suggested}</span></td>
                <td>{justification}</td>
                <td>{change_type}</td>
                <td>{confidence:.0%}</td>
                <td><span style="color:{risk_color};font-weight:bold">{risk.upper()}</span></td>
            </tr>"""

        page = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Redline Report — {html.escape(a_name)} vs {html.escape(b_name)}</title>
<style>
body {{ font-family: 'Segoe UI', system-ui, sans-serif; margin: 2rem; color: #1e293b; }}
h1 {{ color: #0f172a; border-bottom: 2px solid #3b82f6; padding-bottom: .5rem; }}
table {{ width: 100%; border-collapse: collapse; margin-top: 1rem; }}
th {{ background: #1e293b; color: white; padding: 10px; text-align: left; }}
td {{ padding: 8px; border-bottom: 1px solid #e2e8f0; vertical-align: top; }}
tr:nth-child(even) {{ background: #f8fafc; }}
.meta {{ color: #64748b; margin-bottom: 1rem; }}
</style>
</head>
<body>
<h1>Redline Report</h1>
<p class="meta"><strong>Contract A:</strong> {html.escape(a_name)} &mdash;
<strong>Contract B:</strong> {html.escape(b_name)} &mdash;
<strong>Total Changes:</strong> {len(changes)}</p>
<table>
<thead>
<tr><th>#</th><th>Clause</th><th>Original</th><th>Suggested</th><th>Justification</th><th>Type</th><th>Confidence</th><th>Risk</th></tr>
</thead>
<tbody>{rows}</tbody>
</table>
</body>
</html>"""
        return page.encode("utf-8"), "text/html"

    def _export_docx(
        self, redline: RedlineModel, a_name: str, b_name: str
    ) -> tuple[bytes, str]:
        """Export as DOCX with tracked-changes style formatting."""
        from docx import Document
        from docx.shared import Pt, RGBColor

        doc = Document()

        # Title
        title = doc.add_heading("Redline Report", level=0)
        title.runs[0].font.color.rgb = RGBColor(0x0F, 0x17, 0x2A)

        doc.add_paragraph(
            f"Contract A: {a_name}\nContract B: {b_name}\n"
            f"Total Changes: {redline.total_changes}"
        )
        doc.add_paragraph("")

        changes = redline.changes_json or []
        for i, change in enumerate(changes, 1):
            clause_type = change.get("clause_type", "")
            doc.add_heading(f"Change {i}: {clause_type}", level=2)

            # Original (strikethrough red)
            p_orig = doc.add_paragraph()
            run_label = p_orig.add_run("Original: ")
            run_label.bold = True
            run_orig = p_orig.add_run(change.get("original_text", ""))
            run_orig.font.color.rgb = RGBColor(0xDC, 0x26, 0x26)
            run_orig.font.strike = True
            run_orig.font.size = Pt(10)

            # Suggested (green)
            p_sug = doc.add_paragraph()
            run_label2 = p_sug.add_run("Suggested: ")
            run_label2.bold = True
            run_sug = p_sug.add_run(change.get("suggested_text", ""))
            run_sug.font.color.rgb = RGBColor(0x16, 0xA3, 0x4A)
            run_sug.font.size = Pt(10)

            # Justification
            p_just = doc.add_paragraph()
            run_j = p_just.add_run("Justification: ")
            run_j.bold = True
            p_just.add_run(change.get("justification", ""))

            # Meta
            meta = (
                f"Type: {change.get('change_type', '')} | "
                f"Confidence: {change.get('confidence', 0):.0%} | "
                f"Risk: {change.get('risk_level', 'low').upper()}"
            )
            p_meta = doc.add_paragraph(meta)
            p_meta.runs[0].font.size = Pt(9) if p_meta.runs else None
            p_meta.runs[0].font.color.rgb = RGBColor(0x64, 0x74, 0x8B) if p_meta.runs else None

        buf = BytesIO()
        doc.save(buf)
        buf.seek(0)
        return buf.read(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

    def _export_pdf_html(
        self, redline: RedlineModel, a_name: str, b_name: str
    ) -> tuple[bytes, str]:
        """Export as print-ready HTML (user prints to PDF)."""
        content, _ = self._export_html(redline, a_name, b_name)
        # Add print styles
        print_style = b"""<style media="print">
@page { margin: 1.5cm; }
body { font-size: 11pt; }
table { page-break-inside: auto; }
tr { page-break-inside: avoid; }
</style>"""
        content = content.replace(b"</head>", print_style + b"\n</head>")
        return content, "text/html"

    def _compute_overall_risk(self, changes: list[RedlineChange]) -> RiskLevel:
        """Compute the overall risk level from individual changes."""
        if not changes:
            return RiskLevel.LOW
        risk_order = {
            RiskLevel.CRITICAL: 4,
            RiskLevel.HIGH: 3,
            RiskLevel.MEDIUM: 2,
            RiskLevel.LOW: 1,
        }
        return max(changes, key=lambda c: risk_order.get(c.risk_level, 0)).risk_level

    def _parse_risk(self, risk_str: str) -> RiskLevel:
        """Parse risk string to RiskLevel enum."""
        mapping = {
            "critical": RiskLevel.CRITICAL,
            "high": RiskLevel.HIGH,
            "medium": RiskLevel.MEDIUM,
            "low": RiskLevel.LOW,
        }
        return mapping.get(risk_str.lower(), RiskLevel.LOW)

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


# Singleton
redlining_service = RedliningService()
