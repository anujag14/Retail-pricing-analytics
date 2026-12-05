import streamlit as st
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np
import os

# ── Page config ──────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="UK Retail Pricing Intelligence",
    page_icon="🛒",
    layout="wide",
)

# ── Load sample data ──────────────────────────────────────────────────────────
DATA_DIR = os.path.join(os.path.dirname(__file__), "data", "samples")

SUPERMARKETS = ["Aldi", "Asda", "Morrisons", "Sainsburys", "Tesco"]
COLORS = {
    "Aldi":       "#004F9F",
    "Asda":       "#78BE20",
    "Morrisons":  "#FFD700",
    "Sainsburys": "#FF6600",
    "Tesco":      "#EE1C25",
}

@st.cache_data
def load_data():
    frames = []
    for name in SUPERMARKETS:
        path = os.path.join(DATA_DIR, f"{name}_sample.csv")
        if os.path.exists(path):
            df = pd.read_csv(path)
            df["supermarket"] = name
            frames.append(df)
    if not frames:
        return None
    return pd.concat(frames, ignore_index=True)

df = load_data()

# ── Header ────────────────────────────────────────────────────────────────────
st.markdown("""
<h1 style='color:#1A3A5C; margin-bottom:0'>🛒 UK Supermarket Pricing Intelligence</h1>
<p style='color:#666; font-size:16px; margin-top:4px'>
End-to-end pricing analytics across 5 UK supermarket chains · Python · SQL · XGBoost · Power BI
</p>
""", unsafe_allow_html=True)

st.divider()

# ── KPI tiles ─────────────────────────────────────────────────────────────────
k1, k2, k3, k4, k5 = st.columns(5)
k1.metric("Products Analysed", "9M+")
k2.metric("Supermarkets", "5")
k3.metric("Mis-priced Products", "70%", help="Products in wrong pricing tier vs competitive positioning")
k4.metric("Avg Price", "£4.73")
k5.metric("XGBoost R²", "0.63", help="Price prediction model (MAE £1.93)")

st.divider()

# ── Charts ────────────────────────────────────────────────────────────────────
col_left, col_right = st.columns(2)

# Average price by supermarket (from known summary stats)
AVG_PRICES = {
    "Aldi":        2.21,
    "Morrisons":   4.85,
    "Tesco":       5.10,
    "Sainsburys":  5.63,
    "Asda":        5.68,
}

with col_left:
    st.subheader("Average Price by Supermarket")
    fig, ax = plt.subplots(figsize=(6, 3.5))
    names = list(AVG_PRICES.keys())
    vals  = list(AVG_PRICES.values())
    bars  = ax.barh(names, vals, color=[COLORS[n] for n in names], edgecolor="white")
    ax.set_xlabel("Average Price (£)")
    ax.xaxis.set_major_formatter(mticker.FormatStrFormatter("£%.2f"))
    for bar, val in zip(bars, vals):
        ax.text(val + 0.05, bar.get_y() + bar.get_height()/2,
                f"£{val:.2f}", va="center", fontsize=9)
    ax.set_xlim(0, 7)
    ax.spines[["top","right"]].set_visible(False)
    ax.set_title("Aldi averages 60% cheaper than Asda/Sainsbury's", fontsize=9, color="#666")
    st.pyplot(fig)
    plt.close()

# Category avg prices
CATEGORY_PRICES = {
    "Home":    12.3,
    "Drinks":   6.6,
    "Beauty":   5.8,
    "Food":     3.9,
    "Bakery":   2.4,
    "Fresh":    2.1,
}

with col_right:
    st.subheader("Average Price by Category")
    fig2, ax2 = plt.subplots(figsize=(6, 3.5))
    cats = list(CATEGORY_PRICES.keys())
    cvals = list(CATEGORY_PRICES.values())
    bars2 = ax2.bar(cats, cvals, color="#1A3A5C", edgecolor="white")
    ax2.set_ylabel("Average Price (£)")
    ax2.yaxis.set_major_formatter(mticker.FormatStrFormatter("£%.1f"))
    for bar, val in zip(bars2, cvals):
        ax2.text(bar.get_x() + bar.get_width()/2, val + 0.2,
                 f"£{val:.1f}", ha="center", fontsize=9)
    ax2.set_ylim(0, 15)
    ax2.spines[["top","right"]].set_visible(False)
    ax2.set_title("Home products show biggest pricing opportunity", fontsize=9, color="#666")
    st.pyplot(fig2)
    plt.close()

# ── Live sample data ──────────────────────────────────────────────────────────
st.divider()
st.subheader("Sample Data Explorer")

if df is not None:
    selected = st.multiselect("Filter by supermarket", SUPERMARKETS, default=SUPERMARKETS)
    filtered = df[df["supermarket"].isin(selected)] if selected else df

    # Try to find a price column
    price_col = next((c for c in df.columns if "price" in c.lower()), None)
    name_col  = next((c for c in df.columns if "name"  in c.lower() or "product" in c.lower()), None)

    if price_col and name_col:
        # Price distribution
        fig3, ax3 = plt.subplots(figsize=(10, 3))
        for sm in selected:
            sub = filtered[filtered["supermarket"] == sm][price_col].dropna()
            sub = sub[sub < sub.quantile(0.95)]  # clip outliers
            ax3.hist(sub, bins=40, alpha=0.5, label=sm, color=COLORS.get(sm, "#999"))
        ax3.set_xlabel("Price (£)")
        ax3.set_ylabel("Count")
        ax3.set_title("Price Distribution by Supermarket (sample data, top 5% outliers clipped)")
        ax3.legend(fontsize=8)
        ax3.spines[["top","right"]].set_visible(False)
        st.pyplot(fig3)
        plt.close()

    st.dataframe(
        filtered[[c for c in [name_col, price_col, "supermarket"] if c]].head(200),
        use_container_width=True,
        height=280,
    )
else:
    st.info("Sample CSVs not found — place `data/samples/Aldi_sample.csv` etc. in the repo to enable live data.")

# ── Model performance ─────────────────────────────────────────────────────────
st.divider()
st.subheader("🤖 ML Model Performance — Price Prediction")

model_df = pd.DataFrame({
    "Model":        ["XGBoost ✓", "Random Forest", "Gradient Boosting", "Linear Regression"],
    "MAE (£)":      [1.93, 1.86, 2.21, 3.44],
    "R²":           [0.63, 0.63, 0.58, 0.19],
    "RMSE (£)":     [4.58, 4.58, 4.89, 6.80],
    "Selected":     ["✅ Best", "", "", ""],
})

st.dataframe(
    model_df.style.applymap(
        lambda v: "background-color:#e8f4ea; font-weight:bold" if v == "✅ Best" else "",
        subset=["Selected"]
    ),
    use_container_width=True,
    hide_index=True,
)

st.caption("XGBoost selected for dashboard — best balance of MAE and interpretability via SHAP feature importance.")

# ── Key findings ──────────────────────────────────────────────────────────────
st.divider()
st.subheader("💡 Key Findings")

f1, f2, f3 = st.columns(3)
with f1:
    st.info("**70% mis-priced**\n\nProducts systematically placed in wrong pricing tier relative to competitive positioning.")
with f2:
    st.info("**Aldi vs Asda: 60% gap**\n\nAldi averages £2.21 vs Asda/Sainsbury's £5.6–5.7 — fundamentally different strategies.")
with f3:
    st.info("**Home products: biggest opportunity**\n\nAverage £12.3 — largest cross-chain pricing gap across all categories.")

# ── Footer ────────────────────────────────────────────────────────────────────
st.divider()
st.markdown("""
<p style='color:#999; font-size:13px'>
Built by <strong>Anuja Gaikwad</strong> · MSc Data Science (Distinction), Coventry University · 
<a href='https://linkedin.com/in/anujagaikwad' style='color:#1A3A5C'>LinkedIn</a> · 
<a href='https://github.com/anujag14' style='color:#1A3A5C'>GitHub</a>
</p>
""", unsafe_allow_html=True)
