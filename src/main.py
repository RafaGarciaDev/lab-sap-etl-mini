"""Lab SAP ETL Mini — SCD Type 2 com SQLite"""
from __future__ import annotations

import random
import sqlite3
import sys
from datetime import datetime

import pandas as pd
from loguru import logger

from src.scd2_handler import SCD2Handler


def generate_sap_extract(run: int = 1) -> pd.DataFrame:
    """
    Simula extração SAP com mudanças entre execuções.
    Run 1 = dados iniciais
    Run 2+ = alguns preços alterados (simula mudança de dados)
    """
    materials = [f"MAT{i:06d}" for i in range(1, 21)]
    tipos = ["FERT", "ROH", "HALB", "HIBE"]

    rows = []
    for mat in materials:
        base_preco = random.uniform(10, 3000)
        # Simula mudança de preço em run > 1 para 30% dos materiais
        if run > 1 and random.random() < 0.30:
            base_preco *= random.uniform(0.8, 1.4)

        rows.append({
            "material_id": mat,
            "descricao": f"Material SAP {mat} v{run}",
            "unidade": random.choice(["UN", "KG", "L"]),
            "tipo": random.choice(tipos),
            "preco_medio": round(base_preco, 2),
        })
    return pd.DataFrame(rows)


def show_history(conn: sqlite3.Connection) -> None:
    """Exibe histórico SCD2 e métricas de auditoria."""
    print("\n📊 Histórico SCD2 (últimos 10 registros com versões):")
    df = pd.read_sql("""
        SELECT material_id, preco_medio, dt_inicio, dt_fim,
               CASE WHEN is_current=1 THEN '✅ ATIVO' ELSE '⏹ EXPIRADO' END as status
        FROM dim_material_scd2
        ORDER BY material_id, dt_inicio DESC
        LIMIT 20
    """, conn)
    print(df.to_string(index=False))

    print("\n📋 Auditoria de execuções:")
    audit = pd.read_sql("SELECT * FROM audit_etl ORDER BY id DESC LIMIT 5", conn)
    print(audit.to_string(index=False))


def main() -> None:
    logger.remove()
    logger.add(sys.stdout, format="<green>{time:HH:mm:ss}</green> | <level>{level}</level> | {message}")

    db_path = "sap_etl.db"
    conn = sqlite3.connect(db_path)

    # Detecta quantas execuções já foram feitas
    run_number = conn.execute("SELECT COUNT(*) FROM audit_etl").fetchone()[0] + 1 \
        if conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='audit_etl'").fetchone() \
        else 1

    logger.info(f"🔄 SAP ETL Mini — Execução #{run_number}")
    logger.info(f"   Banco: {db_path}")

    handler = SCD2Handler(conn)

    # Extrai dados SAP (simulado)
    df = generate_sap_extract(run=run_number)
    logger.info(f"📡 {len(df)} registros extraídos do SAP")

    # Aplica SCD2
    metrics = handler.upsert_scd2(df)

    # Exibe histórico
    show_history(conn)
    conn.close()

    logger.success(f"✅ Banco SQLite salvo em: {db_path}")
    logger.info(f"💡 Execute novamente para ver o SCD2 em ação com dados modificados!")


if __name__ == "__main__":
    main()
