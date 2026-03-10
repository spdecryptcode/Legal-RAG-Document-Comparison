"""Re-embed all existing clauses and store in Qdrant."""

import asyncio
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

async def main():
    from app.clients.vector import vector_client
    from app.services.embeddings import embedding_service
    from app.db.session import async_session_factory
    from app.models.clause import Clause
    from sqlalchemy import select, func

    # 1. Ensure collection exists
    print("Creating Qdrant collection...")
    await vector_client.ensure_collection()
    print("Collection ready.")

    # 2. Load all clauses from DB
    async with async_session_factory() as session:
        result = await session.execute(select(Clause).order_by(Clause.contract_id))
        clauses = result.scalars().all()
        print(f"Found {len(clauses)} clauses across contracts.")

        # Group by contract
        by_contract: dict[str, list] = {}
        for c in clauses:
            by_contract.setdefault(c.contract_id, []).append(c)

        # 3. Embed and store per contract
        for contract_id, contract_clauses in by_contract.items():
            print(f"  Embedding {len(contract_clauses)} clauses for contract {contract_id[:8]}...")
            point_ids = await embedding_service.embed_and_store_clauses(
                clauses=contract_clauses,
                contract_id=contract_id,
            )
            print(f"    Stored {len(point_ids)} points in Qdrant.")

    # 4. Verify
    info = vector_client.collection_info()
    print(f"\nQdrant collection info: {info}")
    print("Done!")


if __name__ == "__main__":
    asyncio.run(main())
