import pandas as pd
from typing import Optional
import logging
import os

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class ContractResolver:
    def __init__(
        self,
        csv_path: str = r"C:\Users\user\Desktop\Algo\getAllContract_clean.csv"
    ):
        self.csv_path = csv_path
        self._df: Optional[pd.DataFrame] = None

    @property
    def df(self) -> pd.DataFrame:
        if self._df is None:
            self._df = pd.read_csv(self.csv_path)

            # ---- Normalize columns ----
            self._df["StrikePrice"] = pd.to_numeric(
                self._df["StrikePrice"], errors="coerce"
            )
            self._df["OptionType"] = self._df["OptionType"].astype(str).str.strip()
            self._df["Symbol"] = self._df["Symbol"].astype(str).str.strip().str.upper()

            # Convert expiry to DATE only (fixes warning)
            self._df["ExpiryDate"] = (
                pd.to_datetime(self._df["ExpiryDate"], errors="coerce", dayfirst=True)
                .dt.date
            )

            logger.info(f"Loaded {len(self._df)} contracts")

        return self._df

    def export_strike_ladder_to_excel(
        self,
        symbol: str,
        center_strike: float,
        expiry_input: str,
        steps: int = 20,
        output_file: str = "strike_ladder.xlsx"
    ) -> pd.DataFrame:

        symbol = symbol.upper().strip()
        expiry_date = pd.to_datetime(
            expiry_input, dayfirst=True, errors="coerce"
        ).date()

        df = self.df[
            (self.df["Symbol"] == symbol)
            & (self.df["ExpiryDate"] == expiry_date)
            & (self.df["OptionType"].isin(["CE", "PE"]))
        ]

        if df.empty:
            raise RuntimeError(
                f"No contracts found for {symbol} {expiry_input}"
            )

        strikes = sorted(df["StrikePrice"].dropna().unique())

        if center_strike not in strikes:
            raise RuntimeError(
                f"Center strike {center_strike} not available"
            )

        idx = strikes.index(center_strike)
        selected = strikes[max(0, idx - steps): idx + steps + 1]

        rows = []

        for strike in selected:
            ce = df[(df["StrikePrice"] == strike) & (df["OptionType"] == "CE")]
            pe = df[(df["StrikePrice"] == strike) & (df["OptionType"] == "PE")]

            rows.append({
                "Symbol": symbol,
                "Expiry": expiry_input,
                "Strike": strike,
                "CE_TradingSymbol": ce.iloc[0]["TradingSymbol"] if not ce.empty else None,
                "CE_GreekToken": str(ce.iloc[0]["GreekToken"]) if not ce.empty else None,
                "PE_TradingSymbol": pe.iloc[0]["TradingSymbol"] if not pe.empty else None,
                "PE_GreekToken": str(pe.iloc[0]["GreekToken"]) if not pe.empty else None,
                "Is_Center_Strike": strike == center_strike
            })

        ladder_df = pd.DataFrame(rows)

        # ---- Excel writer fallback (NO openpyxl crash) ----
        try:
            ladder_df.to_excel(output_file, index=False, engine="openpyxl")
        except ModuleNotFoundError:
            ladder_df.to_excel(output_file, index=False, engine="xlsxwriter")

        logger.info(f"Excel created: {os.path.abspath(output_file)}")
        return ladder_df


# ---------------- MAIN ----------------

def main():
    resolver = ContractResolver()

    symbol = "NIFTY"
    center_strike = 25400
    expiry = "24-FEB-26"

    print("📊 Creating strike ladder Excel...")

    df = resolver.export_strike_ladder_to_excel(
        symbol=symbol,
        center_strike=center_strike,
        expiry_input=expiry,
        steps=20,
        output_file="NIFTY_STRIKE_LADDER_1.xlsx"
    )

    print(f"✅ Done. Rows created: {len(df)}")


if __name__ == "__main__":
    main()
