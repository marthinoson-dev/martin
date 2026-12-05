"""삼성닷컴 냉장고 상품 모니터링 대시보드  —  실행: streamlit run app.py"""
import glob
import os
import re

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

BASE = os.path.dirname(os.path.abspath(__file__))
CHANGE_DIR = os.path.join(BASE, "변경사항")

C_NEW, C_GONE, C_SAMSUNG = "#2563eb", "#dc2626", "#374151"
MALL_COLORS = ["#16a34a", "#f59e0b", "#9333ea", "#0891b2", "#db2777", "#65a30d"]

st.set_page_config(page_title="삼성닷컴 냉장고 모니터링", page_icon="🧊", layout="wide")


# ───────────────────────── 파일 찾기 ─────────────────────────
def latest_db_path():
    """삼성닷컴Product_DB{_}{연_월_일}.xlsx 중 최신, 없으면 최초 DB"""
    cands = []
    for p in glob.glob(os.path.join(BASE, "삼성닷컴Product_DB*.xlsx")):
        m = re.search(r"(\d{4})_(\d{2})_(\d{2})\.xlsx$", p)
        if m:
            cands.append(("".join(m.groups()), p))
    if cands:
        return max(cands)[1]
    fallback = os.path.join(BASE, "삼성닷컴_productDB.xlsx")
    return fallback if os.path.exists(fallback) else None


def change_path():
    for name in ("변경사항.xlsx", "변경사항.csv"):
        p = os.path.join(CHANGE_DIR, name)
        if os.path.exists(p):
            return p
    return None


def mall_paths():
    ps = glob.glob(os.path.join(BASE, "*", "수집", "*_data_*.csv")) + \
         glob.glob(os.path.join(BASE, "*", "수집", "*_data_*.xlsx"))
    return tuple(sorted(ps))


# ───────────────────────── 로드 (mtime 을 캐시 키로) ─────────────────────────
def product_group(name):
    n = str(name)
    if "업소용" in n: return "업소용"
    if "빌트인" in n: return "빌트인"
    if "와인" in n: return "와인냉장고"
    if "+" in n: return "복합(세트)"
    if "양문형" in n: return "양문형"
    if "4도어" in n: return "4도어"
    if "2도어" in n: return "2도어"
    if "1도어" in n and "냉동" in n: return "1도어 냉동고"
    if "1도어" in n: return "1도어 냉장고"
    if "냉동고" in n: return "냉동고"
    return "일반 냉장고"


@st.cache_data
def load_db(path, mtime):
    df = pd.read_excel(path)
    df["제품군"] = df["상품명"].map(product_group)
    return df


@st.cache_data
def load_changes(path, mtime):
    if path.endswith(".xlsx"):
        df = pd.read_excel(path, dtype=str)
    else:
        df = pd.read_csv(path, dtype=str, encoding="utf-8-sig")
    df["날짜"] = pd.to_datetime(df["날짜"]).dt.date
    df["제품군"] = df["상품명"].map(lambda x: product_group(x) if isinstance(x, str) else None)
    return df


@st.cache_data
def load_malls(paths, mtimes):
    frames = []
    for p in paths:
        d = pd.read_csv(p, encoding="utf-8-sig") if p.endswith(".csv") else pd.read_excel(p)
        if "쇼핑몰" not in d.columns:
            d["쇼핑몰"] = os.path.basename(p).split("_data_")[0]
        d["URL"] = d["URL"] if "URL" in d.columns else d.get("상품URL")
        d["원본파일"] = os.path.relpath(p, BASE)
        frames.append(d)
    if not frames:
        return pd.DataFrame()
    df = pd.concat(frames, ignore_index=True)
    for c in ("할인가", "별점", "리뷰수"):
        df[c] = pd.to_numeric(df.get(c), errors="coerce")
    return df


def norm(s):
    return re.sub(r"[^A-Z0-9]", " ", str(s).upper())


def match_malls(malls, models):
    """수집 상품명에 변경사항 모델명이 '독립 토큰'으로 있으면 동일 상품. 렌탈·세트 제외."""
    if malls.empty or not len(models):
        return pd.DataFrame()
    rows = []
    for _, r in malls.iterrows():
        name = str(r["상품명"])
        if re.search(r"렌탈|렌털|세트", name):
            continue
        hit = [m for m in models if re.search(rf"(?<![A-Z0-9]){re.escape(m.upper())}(?![A-Z0-9])", norm(name))]
        if hit:
            rows.append({**r.to_dict(), "매칭모델": max(hit, key=len)})
    out = pd.DataFrame(rows)
    if out.empty:
        return out
    key = out["URL"].fillna(out["상품명"])
    return out.assign(_k=key).drop_duplicates(["쇼핑몰", "_k"]).drop(columns="_k")


def empty_note(msg):
    st.info(msg, icon="ℹ️")


# ───────────────────────── 데이터 준비 ─────────────────────────
db_path, ch_path, m_paths = latest_db_path(), change_path(), mall_paths()
if not db_path:
    st.error("삼성닷컴 DB 파일(삼성닷컴Product_DB*.xlsx)을 찾을 수 없습니다.")
    st.stop()

db = load_db(db_path, os.path.getmtime(db_path))
changes = load_changes(ch_path, os.path.getmtime(ch_path)) if ch_path else pd.DataFrame(
    columns=["날짜", "변동사항", "상품명", "모델명", "용량", "제품군"])
malls = load_malls(m_paths, tuple(os.path.getmtime(p) for p in m_paths))

# ───────────────────────── 사이드바 ─────────────────────────
with st.sidebar:
    st.header("필터")
    dates = sorted(changes["날짜"].dropna().unique(), reverse=True)
    sel_date = st.selectbox("기준일 (변경사항)", dates, format_func=str) if dates else None
    groups = sorted(db["제품군"].unique())
    sel_groups = st.multiselect("제품군", groups, default=groups)
    st.divider()
    st.caption("데이터 파일")
    st.caption(f"• DB: `{os.path.basename(db_path)}`")
    st.caption(f"• 변경사항: `{os.path.basename(ch_path) if ch_path else '없음'}`")
    for p in m_paths:
        st.caption(f"• 외부몰: `{os.path.relpath(p, BASE)}`")

dbf = db[db["제품군"].isin(sel_groups)]
chf = changes[changes["변동사항"].isna() | changes["제품군"].isin(sel_groups)]
real = chf[chf["변동사항"].isin(["신규", "단종"])]
day = real[real["날짜"] == sel_date] if sel_date else real.iloc[0:0]
day_new, day_gone = day[day["변동사항"] == "신규"], day[day["변동사항"] == "단종"]

matched = match_malls(malls, day_new["모델명"].dropna().unique().tolist())
price_map = db.set_index("모델명")["가격"]

# 외부몰 최저가 vs 삼성닷컴 가격 차이
gap = None
if not matched.empty:
    low = matched.groupby("매칭모델")["할인가"].min()
    sp = price_map.reindex(low.index)
    ok = sp.notna() & low.notna() & (sp > 0)
    if ok.any():
        gap = ((low[ok] - sp[ok]) / sp[ok] * 100).mean()

# ───────────────────────── 헤더 + KPI ─────────────────────────
st.title("🧊 삼성닷컴 냉장고 상품 모니터링")
st.caption(f"기준 DB: {os.path.basename(db_path)}  ·  기준일: {sel_date or '-'}")

k1, k2, k3, k4 = st.columns(4)
k1.metric("판매 중 모델", f"{len(dbf):,}개", f"상품(카드) {dbf['상품명'].nunique():,}개", delta_color="off")
k2.metric("신상품 (기준일)", f"{len(day_new):,}건",
          f"누적 {int((real['변동사항'] == '신규').sum()):,}건", delta_color="off")
k3.metric("단종상품 (기준일)", f"{len(day_gone):,}건",
          f"누적 {int((real['변동사항'] == '단종').sum()):,}건", delta_color="off")
n_match = matched["매칭모델"].nunique() if not matched.empty else 0
k4.metric("외부몰 판매 확인", f"{n_match} / {len(day_new)}개",
          f"외부몰 최저가 {gap:+.1f}% (삼성닷컴 대비)" if gap is not None else "가격 비교 불가",
          delta_color="inverse" if gap is not None else "off")

st.divider()

# ───────────────────────── 차트 ① ② ─────────────────────────
c1, c2 = st.columns(2)
with c1:
    st.subheader("① 신상품 쇼핑몰별 가격 비교")
    if matched.empty:
        empty_note("외부몰에서 동일 상품이 확인된 신상품이 없습니다.")
    else:
        bars = matched.groupby(["매칭모델", "쇼핑몰"], as_index=False)["할인가"].min()
        sam = price_map.reindex(bars["매칭모델"].unique()).dropna().rename("할인가").reset_index()
        sam = sam.rename(columns={"모델명": "매칭모델"}).assign(쇼핑몰="삼성닷컴")
        bars = pd.concat([sam, bars], ignore_index=True)
        mall_names = [m for m in bars["쇼핑몰"].unique() if m != "삼성닷컴"]
        cmap = {"삼성닷컴": C_SAMSUNG, **{m: MALL_COLORS[i % len(MALL_COLORS)] for i, m in enumerate(mall_names)}}
        fig = px.bar(bars, x="매칭모델", y="할인가", color="쇼핑몰", barmode="group",
                     color_discrete_map=cmap, labels={"매칭모델": "모델명", "할인가": "가격(원)"},
                     category_orders={"쇼핑몰": ["삼성닷컴"] + mall_names})
        fig.update_layout(yaxis_tickformat=",", height=380, margin=dict(t=10, b=10), legend_title=None)
        st.plotly_chart(fig, width="stretch")
        if "삼성닷컴" not in bars["쇼핑몰"].values:
            st.caption("삼성닷컴 가격이 DB에 없는 모델은 외부몰 가격만 표시됩니다.")

with c2:
    st.subheader("② 일자별 신규·단종 추이")
    if changes.empty:
        empty_note("변경사항 데이터가 없습니다.")
    else:
        all_days = pd.DataFrame({"날짜": sorted(changes["날짜"].dropna().unique())})
        cnt = real.groupby(["날짜", "변동사항"]).size().unstack(fill_value=0)
        cnt = all_days.set_index("날짜").join(cnt).fillna(0).reindex(columns=["신규", "단종"], fill_value=0)
        line = cnt.reset_index().melt("날짜", var_name="구분", value_name="건수")
        fig = px.line(line, x="날짜", y="건수", color="구분", markers=True,
                      color_discrete_map={"신규": C_NEW, "단종": C_GONE})
        fig.update_layout(height=380, margin=dict(t=10, b=10), legend_title=None,
                          xaxis=dict(type="category"))
        st.plotly_chart(fig, width="stretch")
        if len(all_days) == 1:
            st.caption("기록된 날짜가 하루뿐입니다. 모니터링을 반복 실행하면 추이가 쌓입니다.")

# ───────────────────────── 차트 ③ ⑤ ─────────────────────────
c3, c5 = st.columns(2)
with c3:
    st.subheader("③ 제품군별 신규(+) / 단종(−)")
    if day.empty:
        empty_note("기준일에 신규·단종 상품이 없습니다.")
    else:
        dv = day.groupby(["제품군", "변동사항"]).size().unstack(fill_value=0).reindex(
            columns=["신규", "단종"], fill_value=0)
        dv = dv.assign(순증=dv["신규"] - dv["단종"]).sort_values("순증")
        fig = go.Figure()
        fig.add_bar(y=dv.index, x=dv["신규"], name="신규", orientation="h", marker_color=C_NEW)
        fig.add_bar(y=dv.index, x=-dv["단종"], name="단종", orientation="h", marker_color=C_GONE,
                    customdata=dv["단종"], hovertemplate="%{y}: 단종 %{customdata}건<extra></extra>")
        lim = max(dv["신규"].max(), dv["단종"].max(), 1) * 1.15
        fig.update_layout(barmode="relative", height=380, margin=dict(t=10, b=10),
                          xaxis=dict(range=[-lim, lim], zeroline=True, zerolinewidth=2, title="건수"),
                          legend=dict(orientation="h", y=1.08))
        st.plotly_chart(fig, width="stretch")

with c5:
    st.subheader("⑤ 현재 제품군 구성비")
    pie = dbf["제품군"].value_counts().reset_index()
    pie.columns = ["제품군", "모델 수"]
    fig = px.pie(pie, names="제품군", values="모델 수", hole=0.55,
                 color_discrete_sequence=px.colors.qualitative.Set2)
    fig.update_traces(textposition="inside", textinfo="percent+label")
    fig.update_layout(height=380, margin=dict(t=10, b=10), showlegend=False,
                      annotations=[dict(text=f"<b>{len(dbf):,}</b><br>모델", showarrow=False, font_size=18)])
    st.plotly_chart(fig, width="stretch")

# ───────────────────────── 차트 ④ ─────────────────────────
st.subheader("④ 리뷰 수 × 별점 (현재 상품)")
sc = dbf[(dbf["리뷰"] > 0) & dbf["별점"].notna()].drop_duplicates("상품명")
if sc.empty:
    empty_note("리뷰가 있는 상품이 없습니다.")
else:
    fig = px.scatter(sc, x="리뷰", y="별점", color="제품군", log_x=True,
                     hover_data={"상품명": True, "모델명": True, "리뷰": ":,", "별점": True, "제품군": False},
                     color_discrete_sequence=px.colors.qualitative.Set2,
                     labels={"리뷰": "리뷰 수 (로그 축)"})
    fig.update_traces(marker=dict(size=10, opacity=0.8, line=dict(width=0.5, color="white")))
    fig.update_layout(height=420, margin=dict(t=10, b=10), legend_title=None)
    st.plotly_chart(fig, width="stretch")
    st.caption("같은 상품(카드)의 색상 옵션은 리뷰를 공유하므로 상품명 기준 1개 점으로 표시합니다.")

# ───────────────────────── 상세 표 ─────────────────────────
st.divider()
t1, t2, t3 = st.tabs([f"신상품 ({len(day_new)})", f"단종상품 ({len(day_gone)})", f"외부몰 매칭 상세 ({len(matched)})"])
with t1:
    st.dataframe(day_new[["상품명", "모델명", "용량", "제품군"]], width="stretch", hide_index=True)
with t2:
    if day_gone.empty:
        empty_note("기준일에 단종된 상품이 없습니다.")
    else:
        st.dataframe(day_gone[["상품명", "모델명", "용량", "제품군"]], width="stretch", hide_index=True)
with t3:
    if matched.empty:
        empty_note("외부몰에서 동일 상품이 확인된 신상품이 없습니다.")
    else:
        cols = [c for c in ["쇼핑몰", "매칭모델", "상품명", "할인가", "별점", "리뷰수", "판매자", "URL"] if c in matched]
        st.dataframe(matched[cols].sort_values(["매칭모델", "할인가"]), width="stretch", hide_index=True,
                     column_config={"할인가": st.column_config.NumberColumn(format="%,d원"),
                                    "URL": st.column_config.LinkColumn("링크", display_text="열기")})
    st.caption("매칭 기준: 수집 상품명에 모델명이 독립된 단어로 포함된 경우만 동일 상품으로 인정 · 렌탈/세트 상품 제외")
