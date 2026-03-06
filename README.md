# 🔬 Lab: SAP ETL Mini Pipeline — SCD Type 2

> Estudo de ETL incremental com **Slowly Changing Dimension Type 2**. Usa hash MD5 para detectar mudanças em registros SAP e preserva histórico completo com expiração de versões.

---

## 📋 O que é SCD Type 2?

Slowly Changing Dimension Type 2 preserva **todo o histórico** de mudanças de um registro:
- Quando um atributo muda, o registro atual é **expirado** (`dt_fim = hoje`)
- Um **novo registro** é inserido com `dt_inicio = hoje` e `dt_fim = NULL`
- O hash MD5 dos campos monitorados detecta mudanças automaticamente

```
┌─────────────┬─────────┬───────────────┬────────────┐
│ material_id │  preco  │   dt_inicio   │   dt_fim   │
├─────────────┼─────────┼───────────────┼────────────┤
│ MAT000001   │ 100.00  │ 2024-01-01    │ 2024-06-15 │  ← Expirado
│ MAT000001   │ 120.00  │ 2024-06-15    │ NULL       │  ← Atual
└─────────────┴─────────┴───────────────┴────────────┘
```

## 🚀 Uso

```bash
pip install -r requirements.txt

# Execução 1 — carga inicial
python -m src.main

# Execução 2 — atualização incremental (detecta mudanças)
python -m src.main

# Ver histórico no SQLite
sqlite3 sap_etl.db "SELECT * FROM dim_material_scd2 ORDER BY material_id, dt_inicio"
```

## 📄 Licença

MIT — Rafael Garcia
