# Snowflake Cost Optimization Insights

A Streamlit dashboard that shows cost optimization potential throughout a Snowflake account.

![Dashboard overview](https://github.com/Confexx-Consulting/snowflake-cost-optimization-insights/blob/main/snowflake-cost-optimization-insights-dashboard.webp)

[Deutsch](#deutsch) 
---
### Features
 
| Page | Content |
| --- | --- |
| Overview | Credits used per warehouse |
| Attribution | Daily idle and attributed share, daily attributed and idle credits for one warehouse, monthly table with idle rate, share of total credits and `AUTO_SUSPEND` |
| Queuing/Spillage | Queuing time per warehouse and per day (overload, provisioning, repair, transaction blocked), recurring queries with remote spill (by `query_parameterized_hash`) and SQL text lookup by hash |
| Data Catalog | Glossary of the terms used |
 
### Data sources
 
| Source | Used for |
| --- | --- |
| `SNOWFLAKE.ACCOUNT_USAGE.WAREHOUSE_METERING_HISTORY` | Compute and attributed credits per warehouse |
| `SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY` | Queuing times, remote spill, query text |
| `SNOWFLAKE.ACCOUNT_USAGE.QUERY_ATTRIBUTION_HISTORY` | Credits per query for the spill analysis |
| `SHOW WAREHOUSES` | Current `AUTO_SUSPEND` setting |
 
### Requirements
 
- Python 3.10 or later
- Streamlit 1.61 or later
- Packages: `streamlit`, `snowflake-snowpark-python`, `pandas`, `altair`
 
### Installation
 
The app runs as a Streamlit app in Snowflake. There are two options:
 
- **Via Git integration:** Connect Snowflake to this repository ([guide](https://docs.snowflake.com/en/developer-guide/streamlit/features/git-integration)) as git workspace.
- **As a single file:** Create a new Streamlit app in Snowsight and use the content of `insights_app.py` as the app code.
  
### Security notes
 
- The app is read-only. It runs SELECT statements and `SHOW WAREHOUSES` only and changes no settings.
- "Look up query by hash" shows SQL text from `QUERY_HISTORY`, which can contain literal values. Only give access to people who are allowed to see it.
- `GOVERNANCE_VIEWER` grants access to more views than the app uses. Grant the role to dashboard users only.
 
### License
 
MIT License. See [LICENSE](LICENSE).
 
### About
 
Developed by [Confexx Consulting GmbH](https://confexx-consulting.de), an IT and AI consultancy and Snowflake Select Services Partner. Background and the levers to reduce cost: [Snowflake costs in your own account](https://confexx-consulting.de/technologien/snowflake/kosten) (German).
 
Snowflake is a trademark of Snowflake Inc. This project is not affiliated with or endorsed by Snowflake Inc.

---
 
<a id="deutsch"></a>

### Funktionen
 
| Seite | Inhalt |
| --- | --- |
| Overview | Creditverbrauch pro Warehouse |
| Attribution | Anteil von Leerlauf und Nutzung je Tag, Attributed und Idle Credits je Tag für ein Warehouse, Monatstabelle mit Leerlaufquote, Anteil an den Credits gesamt und `AUTO_SUSPEND` |
| Queuing/Spillage | Wartezeit je Warehouse und je Tag (Overload, Provisioning, Repair, Transaction blocked), wiederkehrende Abfragen mit Remote Spill (nach `query_parameterized_hash`) und SQL-Text zu einem Hash |
| Data Catalog | Glossar der verwendeten Begriffe |
 
### Datenquellen
 
| Quelle | Verwendet für |
| --- | --- |
| `SNOWFLAKE.ACCOUNT_USAGE.WAREHOUSE_METERING_HISTORY` | Compute- und Attributed Credits je Warehouse |
| `SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY` | Wartezeiten, Remote Spill, SQL-Text |
| `SNOWFLAKE.ACCOUNT_USAGE.QUERY_ATTRIBUTION_HISTORY` | Credits je Abfrage für die Spill-Auswertung |
| `SHOW WAREHOUSES` | Aktuelle `AUTO_SUSPEND`-Einstellung |
 
### Voraussetzungen
 
- Python 3.10 oder neuer
- Streamlit 1.61 oder neuer
- Pakete: `streamlit`, `snowflake-snowpark-python`, `pandas`, `altair`
 

### Installation
 
Die App läuft als Streamlit-App in Snowflake. Es gibt zwei Wege:
 
- **Über die Git-Integration:** Verbinden Sie dieses Repository als git workspace ([Anleitung](https://docs.snowflake.com/de/developer-guide/streamlit/features/git-integration)).
- **Als einzelne Datei:** Legen Sie in Snowsight eine neue Streamlit-App an und übernehmen Sie den Inhalt von `insights_app.py` als App-Code.

 
### Sicherheitshinweise
 
- Die App liest nur. Sie führt ausschließlich SELECT-Abfragen und `SHOW WAREHOUSES` aus und ändert keine Einstellungen.
- „Look up query by hash“ zeigt SQL-Texte aus `QUERY_HISTORY`, die konkrete Werte enthalten können. Geben Sie den Zugang nur Personen, die sie sehen dürfen.
- `GOVERNANCE_VIEWER` öffnet mehr Ansichten, als die App nutzt. Vergeben Sie die Rolle nur an Nutzer des Dashboards.
 
### Lizenz
 
MIT-Lizenz. Siehe [LICENSE](LICENSE).
 
### Über uns
 
Entwickelt von der [Confexx Consulting GmbH](https://confexx-consulting.de), IT- und AI-Beratung und Snowflake Select Services Partner. Hintergründe und Hebel zum Sparen: [Snowflake-Kosten im eigenen Account sichtbar machen](https://confexx-consulting.de/technologien/snowflake/kosten).
 
Snowflake ist eine Marke der Snowflake Inc. Dieses Projekt steht in keiner Verbindung zur Snowflake Inc. und wird nicht von ihr unterstützt.

 
