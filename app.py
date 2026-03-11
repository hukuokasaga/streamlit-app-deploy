import streamlit as st
import pandas as pd
import altair as alt

st.set_page_config(page_title="CSV Dashboard", layout="wide")
st.title("CSV ダッシュボード")

uploaded_file = st.file_uploader("CSVファイルをアップロード", type="csv")

if uploaded_file is None:
    st.info("CSVファイルをアップロードするとグラフが表示されます。")
    st.stop()

# --- データ読み込み ---
@st.cache_data
def load_csv(file):
    return pd.read_csv(file)

df = load_csv(uploaded_file)

st.subheader("データプレビュー")
st.dataframe(df, use_container_width=True)
st.caption(f"{len(df):,} 行 × {len(df.columns)} 列")

# --- グラフ設定 ---
st.subheader("グラフ設定")

numeric_cols = df.select_dtypes("number").columns.tolist()
all_cols = df.columns.tolist()

if not numeric_cols:
    st.warning("数値列が見つかりませんでした。グラフを表示できません。")
    st.stop()

col1, col2, col3 = st.columns(3)

with col1:
    chart_type = st.selectbox("グラフの種類", ["棒グラフ", "折れ線グラフ", "散布図"])

with col2:
    x_col = st.selectbox("X軸", all_cols)

with col3:
    y_col = st.selectbox("Y軸", numeric_cols)

color_col = st.selectbox("色分け（任意）", ["なし"] + all_cols)

# --- グラフ描画 ---
st.subheader("グラフ")

encode_kwargs = {
    "x": alt.X(x_col, title=x_col),
    "y": alt.Y(y_col, title=y_col),
    "tooltip": all_cols,
}
if color_col != "なし":
    encode_kwargs["color"] = color_col

if chart_type == "棒グラフ":
    chart = alt.Chart(df).mark_bar().encode(**encode_kwargs)
elif chart_type == "折れ線グラフ":
    chart = alt.Chart(df).mark_line(point=True).encode(**encode_kwargs)
else:
    chart = alt.Chart(df).mark_circle(size=80).encode(**encode_kwargs)

st.altair_chart(chart.properties(height=450).interactive(), use_container_width=True)

# --- 基本統計 ---
st.subheader("基本統計量")
st.dataframe(df[numeric_cols].describe(), use_container_width=True)
