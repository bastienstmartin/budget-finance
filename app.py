import streamlit as st
import pandas as pd
import pdfplumber
import plotly.express as px
import plotly.graph_objects as go
import re

st.set_page_config(page_title="💳 BudgetAI", page_icon="💳", layout="centered")

# ── CATÉGORIES ────────────────────────────────────────────────────────────────
CATEGORIES = {
    "🛒 Alimentation": ["carrefour","leclerc","lidl","aldi","intermarche","monoprix","franprix","super u","casino","picard","marche","boulangerie","epicerie","cora","netto","auchan"],
    "🏠 Logement":     ["loyer","edf","engie","eau","gaz","electricite","charges","syndic","bouygues","sfr","orange","free","fibre","assurance"],
    "🚗 Transport":    ["sncf","ratp","navigo","essence","total","bp","shell","autoroute","parking","uber","peage","vinci","blablacar"],
    "🍽️ Restaurants": ["restaurant","brasserie","mcdo","mcdonald","burger king","kfc","subway","pizza","sushi","kebab","bistrot","bar","pub","cafe"],
    "🛍️ Shopping":    ["amazon","zara","h&m","primark","decathlon","ikea","fnac","darty","cdiscount","vinted","shein","asos","zalando"],
    "💊 Santé":        ["pharmacie","medecin","dentiste","kine","mutuelle","ameli","cpam","clinique","hopital","labo"],
    "🎬 Loisirs":      ["netflix","spotify","disney","canal","deezer","cinema","theatre","concert","sport","gym","fitness","piscine"],
    "✈️ Voyages":      ["airbnb","booking","expedia","air france","easyjet","ryanair","hotel","auberge","camping"],
    "💰 Revenus":      ["salaire","virement recu","remboursement","prime","allocation","revenu"],
    "❓ Autre":        [],
}

def categorize(label):
    low = str(label).lower()
    low = (low.replace("é","e").replace("è","e").replace("ê","e")
              .replace("à","a").replace("ô","o").replace("î","i"))
    for cat, kws in CATEGORIES.items():
        if any(k in low for k in kws):
            return cat
    return "❓ Autre"

# ── PARSEURS ──────────────────────────────────────────────────────────────────
def parse_csv(f):
    for sep in [";", ",", "\t"]:
        for enc in ["utf-8", "latin-1", "cp1252"]:
            try:
                df = pd.read_csv(f, sep=sep, encoding=enc, on_bad_lines="skip")
                if len(df.columns) >= 3:
                    return df
            except:
                pass
    return None

def parse_xlsx(f):
    try:
        return pd.read_excel(f)
    except:
        return None

def parse_pdf(f):
    rows = []
    try:
        with pdfplumber.open(f) as pdf:
            for page in pdf.pages:
                for table in (page.extract_tables() or []):
                    for row in table:
                        if row and len(row) >= 3:
                            rows.append(row)
    except:
        return None
    if not rows:
        return None
    df = pd.DataFrame(rows[1:], columns=rows[0])
    return df

def detect_columns(df):
    cols = {c.lower(): c for c in df.columns}
    date_col  = next((cols[c] for c in cols if re.search(r"date|jour", c)), df.columns[0])
    label_col = next((cols[c] for c in cols if re.search(r"lib|label|descr|op.ra|intit", c)), df.columns[1])
    amt_col   = next((cols[c] for c in cols if re.search(r"mont|amount|d.bit|cr.dit|somme", c)), df.columns[-1])
    return date_col, label_col, amt_col

def build_transactions(df):
    date_col, label_col, amt_col = detect_columns(df)
    out = pd.DataFrame()
    out["Date"]    = pd.to_datetime(df[date_col], dayfirst=True, errors="coerce")
    out["Libellé"] = df[label_col].astype(str).str.strip()
    amt = (df[amt_col].astype(str)
           .str.replace(" ", "", regex=False)
           .str.replace(",", ".", regex=False)
           .str.replace(r"[^\d.\-]", "", regex=True))
    out["Montant"]   = pd.to_numeric(amt, errors="coerce")
    out             = out.dropna(subset=["Montant"])
    out["Catégorie"] = out["Libellé"].apply(categorize)
    out["Mois"]      = out["Date"].dt.to_period("M").astype(str)
    return out.reset_index(drop=True)

# ── INTERFACE ─────────────────────────────────────────────────────────────────
st.title("💳 BudgetAI")
st.caption("Analyseur intelligent de relevés bancaires")

uploaded = st.file_uploader(
    "📂 Importe ton relevé bancaire",
    type=["csv", "xlsx", "xls", "pdf"],
    help="CSV, Excel ou PDF exporté depuis ta banque"
)

if uploaded is None:
    st.info("👆 Importe un fichier CSV, Excel ou PDF pour commencer")
    with st.expander("ℹ️ Comment exporter depuis ta banque ?"):
        st.markdown("""
        | Banque | Chemin |
        |--------|--------|
        | **BNP / Hello Bank** | Compte → Télécharger → CSV |
        | **Crédit Agricole** | Mes comptes → Relevé → Export |
        | **Société Générale** | Télécharger les opérations → CSV |
        | **Boursorama** | Historique → Exporter → CSV |
        | **N26 / Revolut** | Paramètres → Exporter les transactions |
        | **LCL** | Mes comptes → Exporter |
        """)
    st.stop()

# ── CHARGEMENT ────────────────────────────────────────────────────────────────
with st.spinner("Lecture du fichier..."):
    ext = uploaded.name.split(".")[-1].lower()
    raw_df = None
    if ext == "csv":
        raw_df = parse_csv(uploaded)
    elif ext in ["xlsx", "xls"]:
        raw_df = parse_xlsx(uploaded)
    elif ext == "pdf":
        raw_df = parse_pdf(uploaded)

if raw_df is None or raw_df.empty:
    st.error("❌ Impossible de lire le fichier. Vérifie le format.")
    st.stop()

df = build_transactions(raw_df)

if df.empty:
    st.error("❌ Aucune transaction détectée.")
    st.stop()

st.success(f"✅ {len(df)} transactions chargées")

# ── MÉTRIQUES ─────────────────────────────────────────────────────────────────
depenses  = df[df["Montant"] < 0]["Montant"].abs().sum()
revenus   = df[df["Montant"] > 0]["Montant"].sum()
solde     = revenus - depenses

c1, c2, c3 = st.columns(3)
c1.metric("💚 Revenus",   f"+{revenus:.0f}€")
c2.metric("🔴 Dépenses",  f"-{depenses:.0f}€")
c3.metric("💙 Solde net", f"{solde:+.0f}€")

st.divider()

# ── ONGLETS ───────────────────────────────────────────────────────────────────
tab1, tab2, tab3, tab4 = st.tabs(["📊 Graphiques", "📋 Transactions", "💰 Budget", "📅 Par mois"])

# ── GRAPHIQUES ────────────────────────────────────────────────────────────────
with tab1:
    dep_df = df[df["Montant"] < 0].copy()
    dep_df["Montant"] = dep_df["Montant"].abs()
    by_cat = (dep_df.groupby("Catégorie")["Montant"]
              .sum().reset_index()
              .sort_values("Montant", ascending=False))

    if not by_cat.empty:
        fig_pie = px.pie(
            by_cat, values="Montant", names="Catégorie",
            title="Répartition des dépenses",
            color_discrete_sequence=px.colors.qualitative.Vivid
        )
        fig_pie.update_traces(textposition="inside", textinfo="percent+label")
        st.plotly_chart(fig_pie, use_container_width=True)

        fig_bar = px.bar(
            by_cat, x="Catégorie", y="Montant",
            title="Dépenses par catégorie",
            color="Montant", color_continuous_scale="Reds"
        )
        fig_bar.update_layout(xaxis_tickangle=-40)
        st.plotly_chart(fig_bar, use_container_width=True)
    else:
        st.info("Aucune dépense détectée.")

# ── TRANSACTIONS ──────────────────────────────────────────────────────────────
with tab2:
    st.subheader("📋 Toutes les transactions")

    col1, col2 = st.columns(2)
    search     = col1.text_input("🔍 Rechercher", placeholder="Ex: Carrefour...")
    filtre_cat = col2.selectbox("Catégorie", ["Toutes"] + list(CATEGORIES.keys()))

    disp = df.copy()
    if search:
        disp = disp[disp["Libellé"].str.contains(search, case=False, na=False)]
    if filtre_cat != "Toutes":
        disp = disp[disp["Catégorie"] == filtre_cat]

    st.dataframe(
        disp[["Date", "Libellé", "Montant", "Catégorie"]]
        .style.format({"Montant": "{:+.2f}€"}),
        use_container_width=True, height=400
    )
    st.caption(f"{len(disp)} transactions affichées")

    csv_out = disp.to_csv(index=False, sep=";").encode("utf-8")
    st.download_button("⬇️ Exporter CSV catégorisé", csv_out,
                       "budget_categorise.csv", "text/csv")

# ── BUDGET ────────────────────────────────────────────────────────────────────
with tab3:
    st.subheader("💰 Budget par catégorie")
    dep_df2 = df[df["Montant"] < 0].copy()
    dep_df2["Montant"] = dep_df2["Montant"].abs()
    by_cat2 = (dep_df2.groupby("Catégorie")["Montant"]
               .sum().reset_index()
               .sort_values("Montant", ascending=False))

    for _, row in by_cat2.iterrows():
        pct = (row["Montant"] / depenses * 100) if depenses > 0 else 0
        st.markdown(f"**{row['Catégorie']}** — {row['Montant']:.2f}€ &nbsp;`{pct:.1f}%`")
        st.progress(min(pct / 100, 1.0))
        st.write("")

# ── PAR MOIS ──────────────────────────────────────────────────────────────────
with tab4:
    st.subheader("📅 Évolution mensuelle")
    monthly = df.groupby("Mois").agg(
        Revenus=("Montant",  lambda x: x[x > 0].sum()),
        Dépenses=("Montant", lambda x: x[x < 0].abs().sum()),
    ).reset_index()
    monthly["Solde"] = monthly["Revenus"] - monthly["Dépenses"]

    fig_m = go.Figure()
    fig_m.add_bar(x=monthly["Mois"], y=monthly["Revenus"],
                  name="Revenus",  marker_color="#10b981")
    fig_m.add_bar(x=monthly["Mois"], y=monthly["Dépenses"],
                  name="Dépenses", marker_color="#ef4444")
    fig_m.add_scatter(x=monthly["Mois"], y=monthly["Solde"],
                      name="Solde", line=dict(color="#818cf8", width=2))
    fig_m.update_layout(barmode="group", title="Revenus vs Dépenses par mois")
    st.plotly_chart(fig_m, use_container_width=True)

    st.dataframe(
        monthly.style.format({
            "Revenus":  "{:.2f}€",
            "Dépenses": "{:.2f}€",
            "Solde":    "{:+.2f}€"
        }),
        use_container_width=True
    )
