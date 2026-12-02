import os
import joblib
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from sklearn.metrics import mean_absolute_error, r2_score
from sklearn.ensemble import RandomForestRegressor
from sklearn.model_selection import LeaveOneOut
from supabase import create_client, Client
from dotenv import load_dotenv

plt.rcParams['font.family'] = 'Meiryo'

load_dotenv()
SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")
supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)

response = supabase.table("surf_logs").select("*").execute()
df = pd.DataFrame(response.data)

# 異常値・欠損値の除外
features = ['wave_h', 'wind_speed', 'wind_sin', 'wind_cos', 'tide_h']
df['user_score'] = pd.to_numeric(df['user_score'], errors='coerce')
df['ai_score'] = pd.to_numeric(df['ai_score'], errors='coerce')
df = df[(df['user_score'] >= 0) & (df['user_score'] <= 100)]
df = df.dropna(subset=features + ['user_score'])

is_beg = df['user_name'].astype(str).str.lower().isin(['beginner', 'ビギナー'])
df_beg = df[is_beg].copy()
df_pro = df[~is_beg].copy()

# ==================================================
# 1. 従来の方法（運用時に記録された ai_score での評価）
# ==================================================
print("=== ① 従来評価（運用時リアルタイム記録 ai_score） ===")
for label, sub in [("ビギナー", df_beg), ("プロ", df_pro)]:
    valid = sub.dropna(subset=['ai_score'])
    mae = mean_absolute_error(valid['user_score'], valid['ai_score'])
    r2 = r2_score(valid['user_score'], valid['ai_score'])
    print(f"【{label}】 件数: {len(valid)}件 | MAE: {mae:.2f} 点 | R^2: {r2:.3f}")

# ==================================================
# 2. 新しい方法（全データを用いた Leave-One-Out 交差検証）
# ==================================================
def run_loocv(sub_df):
    X = sub_df[features].values
    y = sub_df['user_score'].values
    loo = LeaveOneOut()
    preds = []
    for train_idx, test_idx in loo.split(X):
        model = RandomForestRegressor(n_estimators=100, random_state=42)
        model.fit(X[train_idx], y[train_idx])
        preds.append(model.predict(X[test_idx])[0])
    return y, np.array(preds)

y_beg, pred_beg = run_loocv(df_beg)
y_pro, pred_pro = run_loocv(df_pro)

mae_beg_cv, r2_beg_cv = mean_absolute_error(y_beg, pred_beg), r2_score(y_beg, pred_beg)
mae_pro_cv, r2_pro_cv = mean_absolute_error(y_pro, pred_pro), r2_score(y_pro, pred_pro)

print("\n=== ② 交差検証評価（最新全データ LOOCV） ===")
print(f"【ビギナー】 件数: {len(y_beg)}件 | MAE: {mae_beg_cv:.2f} 点 | R^2: {r2_beg_cv:.3f}")
print(f"【プロ】     件数: {len(y_pro)}件 | MAE: {mae_pro_cv:.2f} 点 | R^2: {r2_pro_cv:.3f}")

# LOOCV版 散布図の出力
plt.figure(figsize=(8, 8))
plt.plot([0, 100], [0, 100], '--', color='red', linewidth=2, label='完全一致 (理想)')
plt.scatter(y_beg, pred_beg, alpha=0.75, color='#1f77b4', edgecolors='k', s=85, marker='o',
            label=f'ビギナー (MAE: {mae_beg_cv:.1f}点, R²: {r2_beg_cv:.2f})')
plt.scatter(y_pro, pred_pro, alpha=0.75, color='#2ca02c', edgecolors='k', s=85, marker='s',
            label=f'プロ・経験者 (MAE: {mae_pro_cv:.1f}点, R²: {r2_pro_cv:.2f})')

plt.xlim(0, 100)
plt.ylim(0, 100)
plt.xlabel('ユーザーが入力した体感スコア (正解)', fontsize=12)
plt.ylabel('AIの予測スコア (LOOCV)', fontsize=12)
plt.title('【レベル別・LOOCV】AI波予測スコアの精度評価', fontsize=14, fontweight='bold')
plt.legend(fontsize=11, loc='upper left')
plt.grid(True, linestyle=':', alpha=0.6)
plt.tight_layout()
plt.savefig('eval_scatter_loocv.png', dpi=300)
print("\n✅ LOOCV散布図を 'eval_scatter_loocv.png' として保存しました。")