#!/usr/bin/env python
"""Find stocks with similar recent historical price change patterns.

Reads cached historical JSON files under ~/.cache/stock/<code>/historical_*.json,
extracts recent percentage change (涨跌幅) sequence for a base stock code, and
computes similarity scores (Pearson correlation on sliding window and optional
DTW distance) for other stocks. Outputs top matches.

Usage:
  python find_similar_stock.py -b 600938 -w 30 -n 20
  python find_similar_stock.py -b 600938 -t 000001 -w 30 --dtw

Flags:
  -b / --base      Base stock code
  -t / --target    Target stock code (for direct comparison, skips scanning all)
  -w / --window    Window length of recent days (default 30)
  -n / --top       Number of top matches to display (default 15)
  --dtw            Also compute a simple DTW distance (slower)
  --min-days       Minimum days required in target series (default window)
  --cache-root     Override cache root (default ~/.cache/stock)
  --debug          Verbose logging
"""

import argparse
import glob
import json
import math
import os
from dataclasses import dataclass
from typing import List, Optional, Tuple

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
from sklearn.preprocessing import MinMaxScaler
from fastdtw import fastdtw
from scipy.spatial.distance import euclidean
from tensorflow.keras.models import Model
from tensorflow.keras.layers import Input, Dense
from tabulate import tabulate


@dataclass
class MatchResult:
    code: str
    corr: float
    dtw: Optional[float]
    tail_volatility: float
    overlap_days: int
    big_changes: int
    historical_high: float
    historical_low: float


def load_history(code: str, cache_root: str) -> Optional[pd.DataFrame]:
    pattern = os.path.join(cache_root, code, 'historical_*.json')
    files = glob.glob(pattern)
    if not files:
        return None
    # choose latest modified file for freshness
    files.sort(key=os.path.getmtime, reverse=True)
    fp = files[0]
    try:
        with open(fp, 'r') as f:
            raw = json.load(f)
        data_rows = raw.get('data', {}).get('data') or []
        if not data_rows:
            return None
        df = pd.DataFrame(data_rows)
        if '日期' not in df.columns or '涨跌幅' not in df.columns:
            return None
        df['日期'] = pd.to_datetime(df['日期'], errors='coerce')
        df = df.dropna(subset=['日期']).sort_values('日期')
        return df
    except Exception:
        return None


def load_history_with_path(code: str, cache_root: str) -> Tuple[Optional[pd.DataFrame], Optional[str]]:
    """Load and also return chosen file path for debug output."""
    pattern = os.path.join(cache_root, code, 'historical_*.json')
    files = glob.glob(pattern)
    if not files:
        return None, None
    files.sort(key=os.path.getmtime, reverse=True)
    fp = files[0]
    try:
        with open(fp, 'r') as f:
            raw = json.load(f)
        data_rows = raw.get('data', {}).get('data') or []
        if not data_rows:
            return None, fp
        df = pd.DataFrame(data_rows)
        if '日期' not in df.columns or '涨跌幅' not in df.columns:
            return None, fp
        df['日期'] = pd.to_datetime(df['日期'], errors='coerce')
        df = df.dropna(subset=['日期']).sort_values('日期')
        return df, fp
    except Exception:
        return None, fp


def prep_sequence(df: pd.DataFrame, window: int) -> Optional[np.ndarray]:
    seq = df['涨跌幅'].astype(float).to_numpy()
    seq = np.nan_to_num(seq, nan=0.0, posinf=0.0, neginf=0.0)
    if len(seq) < window:
        return None
    return seq[-window:]


def zscore(a: np.ndarray) -> np.ndarray:
    m = a.mean()
    s = a.std()
    if s == 0:
        return np.zeros_like(a)
    return (a - m) / s


def sliding_corr(base: np.ndarray, target: np.ndarray) -> Tuple[float, int]:
    """Compute best Pearson correlation between base and any window in target of same length."""
    w = len(base)
    if len(target) < w:
        return float('nan'), 0
    base_z = zscore(base)
    best = -2.0
    best_days = 0
    for start in range(len(target) - w + 1):
        win = target[start:start + w]
        win_z = zscore(win)
        # Pearson correlation reduces to dot divided by length (since both zscored have mean 0, var 1)
        corr = float(np.dot(base_z, win_z) / w)
        if corr > best:
            best = corr
            best_days = w
    return best, best_days


def dtw_distance(a: np.ndarray, b: np.ndarray) -> float:
    """Classic DTW (O(n^2)). For short windows only."""
    n, m = len(a), len(b)
    dp = np.full((n + 1, m + 1), float('inf'))
    dp[0, 0] = 0.0
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            cost = abs(a[i - 1] - b[j - 1])
            dp[i, j] = cost + min(dp[i - 1, j], dp[i, j - 1], dp[i - 1, j - 1])
    return float(dp[n, m] / (n + m))


def compute_tail_volatility(seq: np.ndarray) -> float:
    return float(np.std(seq))


def compute_dtw(stock1, stock2):
    """
    Computes the DTW distance between two stock price time series using fastdtw.

    Parameters:
    - stock1: list or ndarray, shape (n_samples,)
        The price time series of the first stock.
    - stock2: list or ndarray, shape (n_samples,)
        The price time series of the second stock.

    Returns:
    - distance: float
        The DTW distance between the two time series.
    """
    distance, _ = fastdtw(stock1, stock2, dist=euclidean)
    return distance


def cluster_stocks_kmeans(data, n_clusters=3):
    """
    Clusters stocks based on their price features using K-Means.

    Parameters:
    - data: 2D array-like, shape (n_samples, n_features)
        The price features of the stocks.
    - n_clusters: int, optional, default=3
        The number of clusters to form.

    Returns:
    - labels: ndarray, shape (n_samples,)
        The cluster labels for each stock.
    """
    kmeans = KMeans(n_clusters=n_clusters, random_state=42)
    labels = kmeans.fit_predict(data)
    return labels


def apply_pca(data, n_components=2):
    """
    Applies PCA to reduce the dimensionality of stock price data.

    Parameters:
    - data: 2D array-like, shape (n_samples, n_features)
        The price features of the stocks.
    - n_components: int, optional, default=2
        The number of components to keep.

    Returns:
    - pca_result: ndarray, shape (n_samples, n_components)
        The transformed data with reduced dimensions.
    """
    pca = PCA(n_components=n_components)
    pca_result = pca.fit_transform(data)
    return pca_result


def train_autoencoder(data, encoding_dim=32, epochs=50, batch_size=256):
    """
    Trains an autoencoder to detect anomalies in stock price data.

    Parameters:
    - data: 2D array-like, shape (n_samples, n_features)
        The price features of the stocks.
    - encoding_dim: int, optional, default=32
        The dimensionality of the encoding space.
    - epochs: int, optional, default=50
        The number of epochs to train the model.
    - batch_size: int, optional, default=256
        The batch size used during training.

    Returns:
    - autoencoder: Keras Model
        The trained autoencoder model.
    """
    # Normalize the data
    scaler = MinMaxScaler()
    data_scaled = scaler.fit_transform(data)

    input_dim = data_scaled.shape[1]
    input_layer = Input(shape=(input_dim,))
    encoded = Dense(encoding_dim, activation='relu')(input_layer)
    decoded = Dense(input_dim, activation='sigmoid')(encoded)

    autoencoder = Model(input_layer, decoded)
    autoencoder.compile(optimizer='adam', loss='mean_squared_error')
    autoencoder.fit(data_scaled, data_scaled, epochs=epochs, batch_size=batch_size, shuffle=True)

    return autoencoder


def _get_prefixed_symbol(symbol: str) -> str:
    """
    Convert a raw stock code to prefixed format (SH/SZ/BJ) based on code patterns

    Args:
        symbol: Raw stock code (e.g., '600000')

    Returns:
        Prefixed stock code (e.g., 'SH600000')
    """
    # Shanghai Stock Exchange
    if (symbol.startswith(('600', '601', '603', '605')) or  # Main board
        symbol.startswith('688') or                         # Sci-tech innovation board
        symbol.startswith('900') or                         # B shares
        symbol.startswith('5')):       # Fund/Rights issue
        return f"sh{symbol}"

    # Shenzhen Stock Exchange
    elif (symbol.startswith(('000', '001', '002')) or       # Main board
         symbol.startswith(('300', '301')) or               # Innovation (ChiNext)
         symbol.startswith('200') or                        # B shares
         symbol.startswith('1') and len(symbol) == 6):      # Fund/Bond
        return f"sz{symbol}"

    # Beijing Stock Exchange
    elif symbol.startswith(('83', '87', '88', '889', '82')):
        return f"bj{symbol}"

    # Special cases
    elif (symbol.startswith(('730', '732', '700', '080', '580', '031'))):
        # For application, rights, etc., use Shenzhen prefix as default
        # You may need to refine this logic based on more specific rules
        if symbol.startswith(('730', '732', '700', '580')) and len(symbol) == 6:
            # These are typically Shanghai exchange special codes
            return f"sh{symbol}"
        else:
            return f"sz{symbol}"

    # If no pattern matched, return as-is
    return symbol


def load_stock_names(cache_root: str) -> dict:
    """Load stock names from the latest stock names cache file."""
    names_pattern = os.path.join(cache_root, 'stock_names_*.json')
    files = glob.glob(names_pattern)
    if not files:
        return {}
    # Choose latest modified file
    files.sort(key=os.path.getmtime, reverse=True)
    fp = files[0]
    try:
        with open(fp, 'r') as f:
            data = json.load(f)
        stocks = data.get('data', {}).get('data', {})
        return stocks  # Already {prefixed_code: name}
    except Exception:
        return {}


def find_matches(base_code: str, window: int, top_n: int, use_dtw: bool, dtw_method: str, min_days: int, cache_root: str, debug: bool=False, big_change_threshold: float=4.0, max_volatility: Optional[float]=None, max_big_changes: Optional[int]=None) -> List[MatchResult]:
    base_df, base_fp = load_history_with_path(base_code, cache_root)
    if base_df is None:
        raise SystemExit(f"Base code {base_code} not found in cache.")
    base_seq = prep_sequence(base_df, window)
    if base_seq is None:
        raise SystemExit(f"Base code {base_code} lacks {window} days.")

    if debug:
        print(f"[DEBUG] Loaded base {base_code}: file={base_fp} total_rows={len(base_df)} using last {window} days window.")
        # list all historical files for base
        base_files = sorted(glob.glob(os.path.join(cache_root, base_code, 'historical_*.json')))
        for bf in base_files:
            print(f"[DEBUG]   base_file_option={bf}")

    # collect all codes
    dirs = [d for d in glob.glob(os.path.join(cache_root, '*')) if os.path.isdir(d)]
    codes = [os.path.basename(d) for d in dirs]
    if debug:
        print(f"[DEBUG] Scanning {len(codes)-1} other codes for similarity...")
    results: List[MatchResult] = []
    scanned = 0
    for code in codes:
        if code == base_code:
            continue
        scanned += 1
        df, fp = load_history_with_path(code, cache_root)
        if df is None:
            if debug:
                print(f"[DEBUG] {scanned} scanned - skipped {code} (no data) file_pattern={os.path.join(cache_root, code, 'historical_*.json')}")
            continue
        if len(df) < min_days:
            if debug:
                print(f"[DEBUG] {scanned} scanned - skipped {code} (<{min_days} days) file={fp}")
            continue
        target_seq_full = df['涨跌幅'].astype(float).to_numpy()
        target_seq_full = np.nan_to_num(target_seq_full, nan=0.0, posinf=0.0, neginf=0.0)
        historical_high = 0.0
        historical_low = 0.0
        if '最高' in df.columns and '最低' in df.columns:
            seq_window = df.iloc[-window:] if len(df) >= window else df
            historical_high = float(seq_window['最高'].max())
            historical_low = float(seq_window['最低'].min())
        corr, overlap = sliding_corr(base_seq, target_seq_full)
        if math.isnan(corr):
            if debug:
                print(f"[DEBUG] {scanned} scanned - correlation NaN for {code} file={fp}")
            continue
        dtw_val = None
        if use_dtw:
            if dtw_method == 'fastdtw':
                dtw_val = compute_dtw(zscore(base_seq), zscore(target_seq_full[-window:]))
            else:
                dtw_val = dtw_distance(zscore(base_seq), zscore(target_seq_full[-window:]))
        tail_vol = compute_tail_volatility(target_seq_full[-window:]) if len(target_seq_full) >= window else compute_tail_volatility(target_seq_full)
        big_changes_count = int(np.sum(np.abs(target_seq_full[-window:]) > big_change_threshold))
        results.append(MatchResult(code=code, corr=corr, dtw=dtw_val, tail_volatility=tail_vol, overlap_days=overlap, big_changes=big_changes_count, historical_high=historical_high, historical_low=historical_low))
        if debug:
            print(f"[DEBUG] scanned {scanned} code={code} file={fp} rows={len(df)} corr={corr:.4f} dtw={(dtw_val if dtw_val is not None else '-')} tail_vol={tail_vol:.4f} big_changes={big_changes_count}")
            other_files = sorted(glob.glob(os.path.join(cache_root, code, 'historical_*.json')))
            for of in other_files:
                print(f"[DEBUG]   code_file_option={of}")

    if debug:
        print(f"[DEBUG] Finished scanning {scanned} codes. Raw matches={len(results)}")

    def sort_key(r: MatchResult):
        return (
            -r.corr,
            r.tail_volatility,
            r.dtw if r.dtw is not None else 0.0,
        )
    results.sort(key=sort_key)
    top = results[:top_n]
    if debug:
        print(f"[DEBUG] Returning top {len(top)} matches")
    return top


def format_output(results: List[MatchResult], base_code: str, window: int, cache_root: str, is_stable_mode: bool=False):
    name_map = load_stock_names(cache_root)
    data = []
    for r in results:
        name = name_map.get(r.code, "Unknown")
        data.append({
            "Code": r.code,
            "Name": name,
            "Correlation": r.corr if not is_stable_mode else f"Rank {results.index(r)+1}",
            "DTW": r.dtw if r.dtw is not None else "-",
            "Volatility": r.tail_volatility,
            "Overlap Days": r.overlap_days,
            "Big Changes": r.big_changes,
            "Historical High": r.historical_high,
            "Historical Low": r.historical_low,
        })
    df = pd.DataFrame(data)
    # Double the header widths by padding
    headers = list(df.columns)
    if is_stable_mode:
        chinese_headers = ["代码", "名称", "稳定性排名", "DTW", "波动", "重叠天数", "大变动", "历史最高", "历史最低"]
    else:
        chinese_headers = ["代码", "名称", "相关性", "DTW", "波动", "重叠天数", "大变动", "历史最高", "历史最低"]
    combined_headers = [f"{eng} ({chi})" for eng, chi in zip(headers, chinese_headers)]
    padded_headers = combined_headers  # No extra padding for compactness
    if is_stable_mode:
        print(f"\nMost stable stocks window={window}\n")
    else:
        print(f"\nBase code: {base_code} window={window}\n")
    print(tabulate(df, headers=padded_headers, tablefmt="plain", colalign=["left"] * len(headers), floatfmt=".4f", showindex=False))


def load_history(code: str, cache_root: str) -> Optional[pd.DataFrame]:
    pattern = os.path.join(cache_root, code, 'historical_*.json')
    files = glob.glob(pattern)
    if not files:
        return None
    # choose latest modified file for freshness
    files.sort(key=os.path.getmtime, reverse=True)
    fp = files[0]
    try:
        with open(fp, 'r') as f:
            raw = json.load(f)
        data_rows = raw.get('data', {}).get('data') or []
        if not data_rows:
            return None
        df = pd.DataFrame(data_rows)
        if '日期' not in df.columns or '涨跌幅' not in df.columns:
            return None
        df['日期'] = pd.to_datetime(df['日期'], errors='coerce')
        df = df.dropna(subset=['日期']).sort_values('日期')
        return df
    except Exception:
        return None


def load_history_with_path(code: str, cache_root: str) -> Tuple[Optional[pd.DataFrame], Optional[str]]:
    """Load and also return chosen file path for debug output."""
    pattern = os.path.join(cache_root, code, 'historical_*.json')
    files = glob.glob(pattern)
    if not files:
        return None, None
    files.sort(key=os.path.getmtime, reverse=True)
    fp = files[0]
    try:
        with open(fp, 'r') as f:
            raw = json.load(f)
        data_rows = raw.get('data', {}).get('data') or []
        if not data_rows:
            return None, fp
        df = pd.DataFrame(data_rows)
        if '日期' not in df.columns or '涨跌幅' not in df.columns:
            return None, fp
        df['日期'] = pd.to_datetime(df['日期'], errors='coerce')
        df = df.dropna(subset=['日期']).sort_values('日期')
        return df, fp
    except Exception:
        return None, fp


def prep_sequence(df: pd.DataFrame, window: int) -> Optional[np.ndarray]:
    seq = df['涨跌幅'].astype(float).to_numpy()
    seq = np.nan_to_num(seq, nan=0.0, posinf=0.0, neginf=0.0)
    if len(seq) < window:
        return None
    return seq[-window:]


def zscore(a: np.ndarray) -> np.ndarray:
    m = a.mean()
    s = a.std()
    if s == 0:
        return np.zeros_like(a)
    return (a - m) / s


def sliding_corr(base: np.ndarray, target: np.ndarray) -> Tuple[float, int]:
    """Compute best Pearson correlation between base and any window in target of same length."""
    w = len(base)
    if len(target) < w:
        return float('nan'), 0
    base_z = zscore(base)
    best = -2.0
    best_days = 0
    for start in range(len(target) - w + 1):
        win = target[start:start + w]
        win_z = zscore(win)
        # Pearson correlation reduces to dot divided by length (since both zscored have mean 0, var 1)
        corr = float(np.dot(base_z, win_z) / w)
        if corr > best:
            best = corr
            best_days = w
    return best, best_days


def dtw_distance(a: np.ndarray, b: np.ndarray) -> float:
    """Classic DTW (O(n^2)). For short windows only."""
    n, m = len(a), len(b)
    dp = np.full((n + 1, m + 1), float('inf'))
    dp[0, 0] = 0.0
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            cost = abs(a[i - 1] - b[j - 1])
            dp[i, j] = cost + min(dp[i - 1, j], dp[i, j - 1], dp[i - 1, j - 1])
    return float(dp[n, m] / (n + m))


def compute_tail_volatility(seq: np.ndarray) -> float:
    return float(np.std(seq))


def find_stable_stocks(window: int, top_n: int, min_days: int, cache_root: str, debug: bool=False, big_change_threshold: float=4.0, max_volatility: Optional[float]=None, max_big_changes: Optional[int]=None) -> List[MatchResult]:
    # collect all codes
    dirs = [d for d in glob.glob(os.path.join(cache_root, '*')) if os.path.isdir(d)]
    codes = [os.path.basename(d) for d in dirs]
    if debug:
        print(f"[DEBUG] Scanning {len(codes)} codes for stability...")
    results: List[MatchResult] = []
    scanned = 0
    for code in codes:
        scanned += 1
        df, fp = load_history_with_path(code, cache_root)
        if df is None:
            if debug:
                print(f"[DEBUG] {scanned} scanned - skipped {code} (no data) file_pattern={os.path.join(cache_root, code, 'historical_*.json')}")
            continue
        if len(df) < min_days:
            if debug:
                print(f"[DEBUG] {scanned} scanned - skipped {code} (<{min_days} days) file={fp}")
            continue
        target_seq_full = df['涨跌幅'].astype(float).to_numpy()
        target_seq_full = np.nan_to_num(target_seq_full, nan=0.0, posinf=0.0, neginf=0.0)
        if len(target_seq_full) < window:
            if debug:
                print(f"[DEBUG] {scanned} scanned - skipped {code} (<{window} days in sequence)")
            continue
        seq = target_seq_full[-window:]
        tail_vol = compute_tail_volatility(seq)
        big_changes_count = int(np.sum(np.abs(seq) > big_change_threshold))
        historical_high = 0.0
        historical_low = 0.0
        if '最高' in df.columns and '最低' in df.columns:
            historical_high = float(df['最高'].iloc[-window:].max())
            historical_low = float(df['最低'].iloc[-window:].min())
        # For stable mode, corr=0.0, dtw=None, overlap_days=window
        results.append(MatchResult(code=code, corr=0.0, dtw=None, tail_volatility=tail_vol, overlap_days=window, big_changes=big_changes_count, historical_high=historical_high, historical_low=historical_low))
        if debug:
            print(f"[DEBUG] scanned {scanned} code={code} file={fp} rows={len(df)} vol={tail_vol:.4f} big_changes={big_changes_count}")

    if debug:
        print(f"[DEBUG] Finished scanning {scanned} codes. Raw matches={len(results)}")

    def sort_key(r: MatchResult):
        return (r.tail_volatility, r.big_changes)
    results.sort(key=sort_key)
    # Filter by max_volatility and max_big_changes if specified
    filtered_results = results
    if max_volatility is not None:
        filtered_results = [r for r in filtered_results if r.tail_volatility <= max_volatility]
    if max_big_changes is not None:
        filtered_results = [r for r in filtered_results if r.big_changes <= max_big_changes]
    top = filtered_results[:top_n]
    if debug:
        print(f"[DEBUG] Returning top {len(top)} stable stocks")
    return top


def compare_two_stocks(base_code: str, target_code: str, window: int, use_dtw: bool, dtw_method: str, min_days: int, cache_root: str, debug: bool, big_change_threshold: float=4.0) -> MatchResult:
    base_df, base_fp = load_history_with_path(base_code, cache_root)
    if base_df is None:
        raise SystemExit(f"Base code {base_code} not found in cache.")
    base_seq = prep_sequence(base_df, window)
    if base_seq is None:
        raise SystemExit(f"Base code {base_code} lacks {window} days.")

    df, fp = load_history_with_path(target_code, cache_root)
    if df is None:
        raise SystemExit(f"Target code {target_code} not found in cache.")
    if len(df) < min_days:
        raise SystemExit(f"Target code {target_code} lacks {min_days} days.")
    target_seq_full = df['涨跌幅'].astype(float).to_numpy()
    target_seq_full = np.nan_to_num(target_seq_full, nan=0.0, posinf=0.0, neginf=0.0)
    historical_high = 0.0
    historical_low = 0.0
    if '最高' in df.columns and '最低' in df.columns:
        seq_window = df.iloc[-window:] if len(df) >= window else df
        historical_high = float(seq_window['最高'].max())
        historical_low = float(seq_window['最低'].min())
    corr, overlap = sliding_corr(base_seq, target_seq_full)
    if math.isnan(corr):
        raise SystemExit(f"Correlation NaN for {target_code}")
    dtw_val = None
    if use_dtw:
        if dtw_method == 'fastdtw':
            dtw_val = compute_dtw(zscore(base_seq), zscore(target_seq_full[-window:]))
        else:
            dtw_val = dtw_distance(zscore(base_seq), zscore(target_seq_full[-window:]))
    tail_vol = compute_tail_volatility(target_seq_full[-window:]) if len(target_seq_full) >= window else compute_tail_volatility(target_seq_full)
    big_changes_count = int(np.sum(np.abs(target_seq_full[-window:]) > big_change_threshold))
    return MatchResult(code=target_code, corr=corr, dtw=dtw_val, tail_volatility=tail_vol, overlap_days=overlap, big_changes=big_changes_count, historical_high=historical_high, historical_low=historical_low)


def parse_args():
    p = argparse.ArgumentParser(description="Find similar pattern stocks by recent percent change sequence, or find most stable stocks")
    p.add_argument('-b', '--base', help='Base stock code (required unless --find-stable is used)')
    p.add_argument('-t', '--target', help='Target stock code for direct comparison (skips scanning all stocks)')
    p.add_argument('-w', '--window', type=int, default=30, help='Recent window length')
    p.add_argument('-n', '--top', type=int, default=15, help='Top N matches')
    p.add_argument('--dtw', action='store_true', help='Compute DTW distance')
    p.add_argument('--dtw-method', choices=['simple', 'fastdtw'], default='simple', help='DTW method to use (default: simple)')
    p.add_argument('--kmeans', action='store_true', help='Apply K-Means clustering')
    p.add_argument('--n-clusters', type=int, default=3, help='Number of clusters for K-Means (default: 3)')
    p.add_argument('--pca', action='store_true', help='Apply PCA dimensionality reduction')
    p.add_argument('--n-components', type=int, default=2, help='Number of components for PCA (default: 2)')
    p.add_argument('--autoencoder', action='store_true', help='Train autoencoder for anomaly detection')
    p.add_argument('--encoding-dim', type=int, default=32, help='Encoding dimension for autoencoder (default: 32)')
    p.add_argument('--epochs', type=int, default=50, help='Training epochs for autoencoder (default: 50)')
    p.add_argument('--min-days', type=int, default=None, help='Minimum days required in target series')
    p.add_argument('--cache-root', default=os.path.expanduser('~/.cache/stock'), help='Cache root path')
    p.add_argument('--debug', action='store_true', help='Verbose output')
    p.add_argument('--find-stable', action='store_true', help='Find most stable stocks across all available data (no base required)')
    p.add_argument('--stable', action='store_true', help='Prioritize stable stocks with low volatility and few big changes')
    p.add_argument('--max-volatility', type=float, help='Maximum allowed volatility for stable stocks')
    p.add_argument('--max-big-changes', type=int, help='Maximum allowed big changes for stable stocks')
    p.add_argument('--big-change-threshold', type=float, default=4.0, help='Threshold for big change percentage (default 4.0)')
    p.add_argument('--workers', type=int, default=0, help='Parallel workers (0=auto)')
    return p.parse_args()


def main():
    args = parse_args()
    if not args.find_stable and not args.base:
        raise SystemExit("Either -b/--base or --find-stable must be provided")
    if args.find_stable and args.base:
        raise SystemExit("--find-stable cannot be used with -b/--base")
    if args.find_stable and args.target:
        raise SystemExit("--find-stable cannot be used with -t/--target")
    min_days = args.min_days if args.min_days is not None else args.window
    if args.find_stable:
        results = find_stable_stocks(args.window, args.top, min_days, args.cache_root, args.debug, args.big_change_threshold, args.max_volatility, args.max_big_changes)
        format_output(results, "", args.window, args.cache_root, is_stable_mode=True)
    elif args.target:
        if args.target == args.base:
            raise SystemExit("Target cannot be the same as base.")
        result = compare_two_stocks(args.base, args.target, args.window, args.dtw, args.dtw_method, min_days, args.cache_root, args.debug, args.big_change_threshold)
        results = [result]
        format_output(results, args.base, args.window, args.cache_root)
    else:
        # If workers specified enable parallel path using helper; else use existing
        if args.workers != 0:
            results = parallel_find_matches(args.base, args.window, args.top, args.dtw, args.dtw_method, min_days, args.cache_root, args.workers, debug=args.debug, big_change_threshold=args.big_change_threshold, max_volatility=args.max_volatility, max_big_changes=args.max_big_changes)
        else:
            results = find_matches(args.base, args.window, args.top, args.dtw, args.dtw_method, min_days, args.cache_root, debug=args.debug, big_change_threshold=args.big_change_threshold, max_volatility=args.max_volatility, max_big_changes=args.max_big_changes)
        format_output(results, args.base, args.window, args.cache_root)
    if args.debug:
        print(f"Total matches found: {len(results)} (before top filter)")

def _process_code(args_tuple):
    """Worker function for parallel processing."""
    base_seq, window, use_dtw, dtw_method, min_days, cache_root, code, debug, big_change_threshold = args_tuple
    df, fp = load_history_with_path(code, cache_root)
    if df is None:
        if debug:
            return None, f"[DEBUG] skipped {code} (no data)"
        return None, None
    if len(df) < min_days:
        if debug:
            return None, f"[DEBUG] skipped {code} (<{min_days} days) file={fp}"
        return None, None
    target_seq_full = df['涨跌幅'].astype(float).to_numpy()
    target_seq_full = np.nan_to_num(target_seq_full, nan=0.0, posinf=0.0, neginf=0.0)
    historical_high = 0.0
    historical_low = 0.0
    if '最高' in df.columns and '最低' in df.columns:
        seq_window = df.iloc[-window:] if len(df) >= window else df
        historical_high = float(seq_window['最高'].max())
        historical_low = float(seq_window['最低'].min())
    corr, overlap = sliding_corr(base_seq, target_seq_full)
    if math.isnan(corr):
        if debug:
            return None, f"[DEBUG] correlation NaN {code} file={fp}"
        return None, None
    dtw_val = None
    if use_dtw:
        dtw_val = dtw_distance(zscore(base_seq), zscore(target_seq_full[-window:]))
    tail_vol = compute_tail_volatility(target_seq_full[-window:]) if len(target_seq_full) >= window else compute_tail_volatility(target_seq_full)
    big_changes_count = int(np.sum(np.abs(target_seq_full[-window:]) > big_change_threshold))
    res = MatchResult(code=code, corr=corr, dtw=dtw_val, tail_volatility=tail_vol, overlap_days=overlap, big_changes=big_changes_count, historical_high=historical_high, historical_low=historical_low)
    if debug:
        return res, f"[DEBUG] code={code} file={fp} rows={len(df)} corr={corr:.4f} dtw={(dtw_val if dtw_val is not None else '-')} vol={tail_vol:.4f} big_changes={big_changes_count}"
    return res, None

def parallel_find_matches(base_code: str, window: int, top_n: int, use_dtw: bool, dtw_method: str, min_days: int, cache_root: str, workers: int, debug: bool=False, big_change_threshold: float=4.0, max_volatility: Optional[float]=None, max_big_changes: Optional[int]=None) -> List[MatchResult]:
    base_df, base_fp = load_history_with_path(base_code, cache_root)
    if base_df is None:
        raise SystemExit(f"Base code {base_code} not found in cache.")
    base_seq = prep_sequence(base_df, window)
    if base_seq is None:
        raise SystemExit(f"Base code {base_code} lacks {window} days.")
    if debug:
        print(f"[DEBUG] (parallel) Loaded base {base_code} file={base_fp} rows={len(base_df)} window={window}")
    dirs = [d for d in glob.glob(os.path.join(cache_root, '*')) if os.path.isdir(d)]
    codes = [os.path.basename(d) for d in dirs if os.path.basename(d) != base_code]
    if debug:
        print(f"[DEBUG] Starting parallel scan of {len(codes)} codes with workers={workers if workers>0 else 'auto'}")
    if workers <= 0:
        # auto choose min(32, os.cpu_count()+4)
        import multiprocessing
        cpu = multiprocessing.cpu_count() or 4
        workers = min(32, cpu + 4)
    from concurrent.futures import ThreadPoolExecutor, as_completed
    results: List[MatchResult] = []
    debug_msgs: List[str] = []
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futures = [ex.submit(_process_code, (base_seq, window, use_dtw, dtw_method, min_days, cache_root, code, debug, big_change_threshold)) for code in codes]
        for fut in as_completed(futures):
            res, dbg = fut.result()
            if res is not None:
                results.append(res)
            if dbg:
                debug_msgs.append(dbg)
                if debug and len(debug_msgs) % 500 == 0:
                    # periodic flush
                    print("\n".join(debug_msgs))
                    debug_msgs.clear()
    if debug and debug_msgs:
        print("\n".join(debug_msgs))
    # sort
    def sort_key(r: MatchResult):
        return (-r.corr, r.tail_volatility, r.big_changes, r.dtw if r.dtw is not None else 0.0)
    results.sort(key=sort_key)
    # Filter by max_volatility and max_big_changes if specified
    filtered_results = results
    if max_volatility is not None:
        filtered_results = [r for r in filtered_results if r.tail_volatility <= max_volatility]
    if max_big_changes is not None:
        filtered_results = [r for r in filtered_results if r.big_changes <= max_big_changes]
    if debug:
        print(f"[DEBUG] Parallel scan complete. Matches={len(results)}")
    return filtered_results[:top_n]


if __name__ == '__main__':
    main()