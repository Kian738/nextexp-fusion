"""Result QC: failed/NaN/outlier flags, replicate averaging, Z' assay quality."""
import numpy as np
import pandas as pd

NON_FEATURE = ("y", "failed", "replicate")


def clean(df_results, features=None):
    df = df_results.copy().reset_index(drop=True)
    if features is None:
        features = [c for c in df.columns if c not in NON_FEATURE]
    flags = []
    if "failed" in df.columns:
        failed = df["failed"].astype(bool).to_numpy()
        for i in df.index[failed]:
            flags.append({"row": int(i), "reason": "failed run"})
        df = df[~failed]
    y = pd.to_numeric(df["y"], errors="coerce").to_numpy(float)
    ok = np.isfinite(y)
    for i in df.index[~ok]:
        flags.append({"row": int(i), "reason": "nan/inf y"})
    df = df[ok].assign(y=y[ok])
    yy = df["y"].to_numpy(float)
    if len(yy) >= 3:
        med = np.median(yy)
        mad = 1.4826 * np.median(np.abs(yy - med))
        if mad > 0:
            z = (yy - med) / mad
            out = np.abs(z) > 5
            for i, zi in zip(df.index[out], z[out]):
                flags.append({"row": int(i), "reason": f"outlier robust z={zi:.1f}"})
            df = df[~out]
    if len(df):
        clean_df = df.groupby(features, as_index=False)["y"].mean()
    else:
        clean_df = df
    return clean_df, flags


def z_prime(pos, neg):
    pos = np.asarray(pos, float)
    neg = np.asarray(neg, float)
    sd_p = pos.std(ddof=1)
    sd_n = neg.std(ddof=1)
    return 1.0 - 3.0 * (sd_p + sd_n) / abs(pos.mean() - neg.mean())
