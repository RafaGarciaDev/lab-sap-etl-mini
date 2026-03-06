"""
SCD Type 2 Handler — Slowly Changing Dimension com detecção por MD5.
Preserva histórico completo de alterações em registros SAP.
"""
from __future__ import annotations

import hashlib
import sqlite3
from datetime import date
from typing import Any

import pandas as pd
from loguru import logger


class SCD2Handler:
    """
    Implementa SCD Type 2 em SQLite.
    
    Lógica:
    1. Calcula hash MD5 dos campos monitorados
    2. Compara com hash armazenado no registro ativo atual
    3. Se mudou: expira o atual (dt_fim = hoje) e insere novo
    4. Se não mudou: ignora
    5. Se é novo: insere com dt_fim = NULL (ativo)
    """

    MONITORED_FIELDS = ["descricao", "unidade", "tipo", "preco_medio"]

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn
        self._today = date.today().isoformat()
        self._create_schema()

    def _create_schema(self) -> None:
        self._conn.executescript("""
            CREATE TABLE IF NOT EXISTS dim_material_scd2 (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                material_id     TEXT NOT NULL,
                descricao       TEXT,
                unidade         TEXT,
                tipo            TEXT,
                preco_medio     REAL,
                hash_md5        TEXT NOT NULL,
                dt_inicio       TEXT NOT NULL,
                dt_fim          TEXT,
                is_current      INTEGER DEFAULT 1,
                created_at      TEXT DEFAULT (datetime('now'))
            );

            CREATE TABLE IF NOT EXISTS audit_etl (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                executado_em    TEXT DEFAULT (datetime('now')),
                registros_entrada  INTEGER,
                inseridos          INTEGER,
                atualizados        INTEGER,
                expirados          INTEGER,
                sem_alteracao      INTEGER,
                duracao_ms         REAL
            );

            CREATE INDEX IF NOT EXISTS idx_scd2_material_current
                ON dim_material_scd2(material_id, is_current);
        """)
        self._conn.commit()

    @staticmethod
    def _md5(row: dict[str, Any], fields: list[str]) -> str:
        raw = "|".join(str(row.get(f, "")) for f in fields)
        return hashlib.md5(raw.encode()).hexdigest()

    def upsert_scd2(self, df: pd.DataFrame) -> dict[str, int]:
        """
        Processa um DataFrame e aplica lógica SCD2.
        Retorna métricas de execução.
        """
        import time
        start = time.time()

        metrics = {"entrada": len(df), "inseridos": 0, "atualizados": 0, "expirados": 0, "sem_alteracao": 0}

        cur = self._conn.cursor()

        for _, row in df.iterrows():
            mat_id = row["material_id"]
            new_hash = self._md5(row.to_dict(), self.MONITORED_FIELDS)

            # Busca registro ativo atual
            cur.execute(
                "SELECT id, hash_md5 FROM dim_material_scd2 WHERE material_id = ? AND is_current = 1",
                (mat_id,)
            )
            existing = cur.fetchone()

            if existing is None:
                # Novo registro — INSERT direto
                cur.execute("""
                    INSERT INTO dim_material_scd2
                        (material_id, descricao, unidade, tipo, preco_medio, hash_md5, dt_inicio, is_current)
                    VALUES (?, ?, ?, ?, ?, ?, ?, 1)
                """, (mat_id, row.get("descricao"), row.get("unidade"),
                      row.get("tipo"), row.get("preco_medio"), new_hash, self._today))
                metrics["inseridos"] += 1

            elif existing[1] != new_hash:
                # Mudança detectada — expira o atual e insere novo
                cur.execute("""
                    UPDATE dim_material_scd2
                    SET dt_fim = ?, is_current = 0
                    WHERE id = ?
                """, (self._today, existing[0]))
                metrics["expirados"] += 1

                cur.execute("""
                    INSERT INTO dim_material_scd2
                        (material_id, descricao, unidade, tipo, preco_medio, hash_md5, dt_inicio, is_current)
                    VALUES (?, ?, ?, ?, ?, ?, ?, 1)
                """, (mat_id, row.get("descricao"), row.get("unidade"),
                      row.get("preco_medio"), row.get("preco_medio"), new_hash, self._today))
                metrics["atualizados"] += 1

            else:
                metrics["sem_alteracao"] += 1

        self._conn.commit()

        # Registra auditoria
        elapsed_ms = round((time.time() - start) * 1000, 2)
        cur.execute("""
            INSERT INTO audit_etl
                (registros_entrada, inseridos, atualizados, expirados, sem_alteracao, duracao_ms)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (metrics["entrada"], metrics["inseridos"], metrics["atualizados"],
              metrics["expirados"], metrics["sem_alteracao"], elapsed_ms))
        self._conn.commit()

        logger.success(
            f"✅ SCD2 concluído em {elapsed_ms}ms | "
            f"Novos={metrics['inseridos']} | "
            f"Atualizados={metrics['atualizados']} | "
            f"Sem mudança={metrics['sem_alteracao']}"
        )
        return metrics
