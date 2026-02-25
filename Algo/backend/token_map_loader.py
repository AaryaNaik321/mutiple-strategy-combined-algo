"""
Token Map Loader
Builds strike-to-token mapping from Excel file
"""
import pandas as pd

EXCEL_PATH = r"C:\Users\user\Desktop\Algo\backend\NIFTY_STRIKE_LADDER_1.xlsx"

def load_token_map():
    """
    Loads token map: {strike_price: (ce_token, pe_token)}
    """
    df = pd.read_excel(EXCEL_PATH)

    # Ensure we have required columns
    required_cols = ["Strike", "CE_GreekToken", "PE_GreekToken"]
    for col in required_cols:
        if col not in df.columns:
            raise ValueError(f"Missing column in Excel: {col}")

    # Clean data
    df["Strike"] = pd.to_numeric(df["Strike"], errors="coerce")
    df["CE_GreekToken"] = df["CE_GreekToken"].astype(str).str.strip()
    df["PE_GreekToken"] = df["PE_GreekToken"].astype(str).str.strip()

    # Build token map
    token_map = {}
    for _, row in df.iterrows():
        strike = int(row["Strike"])
        ce_token = row["CE_GreekToken"]
        pe_token = row["PE_GreekToken"]
        token_map[strike] = (ce_token, pe_token)

    print(f"Loaded token map for {len(token_map)} strikes")
    return token_map

# Global token map instance
token_map = load_token_map()