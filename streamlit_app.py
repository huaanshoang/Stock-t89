import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import yfinance as yf
from plotly.subplots import make_subplots

st.set_page_config(page_title="Theo dõi chứng khoán", page_icon="📈", layout="wide")


@st.cache_data(ttl=300, show_spinner="Đang tải dữ liệu...")
def load(symbol: str) -> pd.DataFrame:
    """Lấy 3 năm dữ liệu ngày, lưu cache 5 phút."""
    try:
        return yf.Ticker(symbol).history(period="3y", auto_adjust=True)
    except Exception:
        return pd.DataFrame()


def add_indicators(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["MA20"] = df["Close"].rolling(20).mean()
    df["MA50"] = df["Close"].rolling(50).mean()
    delta = df["Close"].diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    df["RSI"] = 100 - 100 / (1 + gain / loss)
    return df


st.title("Theo dõi chứng khoán")

with st.sidebar:
    raw = st.text_area("Danh sách mã (cách nhau bằng dấu phẩy)",
                       "AAPL, MSFT, NVDA, FPT.VN, VNM.VN")
    days = {"1 tháng": 30, "3 tháng": 91, "6 tháng": 182, "1 năm": 365, "2 năm": 730}
    period = st.selectbox("Khoảng thời gian", list(days), index=2)
    if st.button("Làm mới dữ liệu"):
        st.cache_data.clear()

symbols = list(dict.fromkeys(s.strip().upper() for s in raw.split(",") if s.strip()))
data = {s: load(s) for s in symbols}
missing = [s for s, d in data.items() if len(d) < 2]
data = {s: add_indicators(d) for s, d in data.items() if len(d) >= 2}

if missing:
    st.warning(f"Không lấy được dữ liệu: {', '.join(missing)}. Kiểm tra lại mã hoặc thử lại sau.")
if not data:
    st.info("Nhập ít nhất một mã hợp lệ ở thanh bên.")
    st.stop()

# Bảng giá
rows = []
for s, d in data.items():
    last, prev = d["Close"].iloc[-1], d["Close"].iloc[-2]
    rows.append({"Mã": s, "Giá": last, "Thay đổi %": (last / prev - 1) * 100,
                 "Khối lượng": d["Volume"].iloc[-1], "RSI": d["RSI"].iloc[-1],
                 "Ngày": d.index[-1].strftime("%d/%m/%Y")})
st.dataframe(pd.DataFrame(rows), hide_index=True, column_config={
    "Giá": st.column_config.NumberColumn(format="%.2f"),
    "Thay đổi %": st.column_config.NumberColumn(format="%+.2f%%"),
    "RSI": st.column_config.NumberColumn(format="%.1f"),
})

tab_chart, tab_compare, tab_alert = st.tabs(["Biểu đồ", "So sánh", "Cảnh báo giá"])


def cut(df):
    return df[df.index >= df.index[-1] - pd.Timedelta(days=days[period])]


with tab_chart:
    symbol = st.selectbox("Chọn mã", list(data))
    d = cut(data[symbol])
    fig = make_subplots(rows=3, cols=1, shared_xaxes=True,
                        row_heights=[0.6, 0.2, 0.2], vertical_spacing=0.03)
    fig.add_trace(go.Candlestick(x=d.index, open=d["Open"], high=d["High"],
                                 low=d["Low"], close=d["Close"], name="Giá"), 1, 1)
    for ma in ("MA20", "MA50"):
        fig.add_trace(go.Scatter(x=d.index, y=d[ma], name=ma), 1, 1)
    fig.add_trace(go.Bar(x=d.index, y=d["Volume"], name="Khối lượng"), 2, 1)
    fig.add_trace(go.Scatter(x=d.index, y=d["RSI"], name="RSI"), 3, 1)
    for level in (30, 70):
        fig.add_hline(y=level, line_dash="dot", row=3, col=1)
    fig.update_layout(height=700, xaxis_rangeslider_visible=False,
                      margin=dict(l=10, r=10, t=10, b=10),
                      legend=dict(orientation="h"))
    st.plotly_chart(fig)
    st.download_button("Tải dữ liệu CSV", d.to_csv().encode("utf-8-sig"),
                       f"{symbol}.csv", "text/csv")

with tab_compare:
    # Lợi nhuận % tính từ phiên đầu tiên trong khoảng đã chọn
    series = {}
    for s, d in data.items():
        close = cut(d)["Close"]
        close.index = close.index.tz_localize(None).normalize()
        series[s] = (close / close.iloc[0] - 1) * 100
    st.line_chart(pd.DataFrame(series).sort_index().ffill(), y_label="%")

with tab_alert:
    s = st.selectbox("Mã cần theo dõi", list(data))
    price = float(data[s]["Close"].iloc[-1])
    low = st.number_input("Báo khi giá xuống dưới", value=price * 0.95, key=f"low_{s}")
    high = st.number_input("Báo khi giá vượt trên", value=price * 1.05, key=f"high_{s}")
    if price <= low:
        st.error(f"{s} đang ở {price:,.2f}, dưới ngưỡng {low:,.2f}.")
    elif price >= high:
        st.success(f"{s} đang ở {price:,.2f}, trên ngưỡng {high:,.2f}.")
    else:
        st.info(f"{s} đang ở {price:,.2f}, nằm trong ngưỡng.")

st.caption("Nguồn: Yahoo Finance. Dữ liệu có thể trễ và không phải lời khuyên đầu tư.")

