from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")
    db_path: str = "./data/marketframe.db"
    binance_ws_url: str = "wss://stream.binance.com:9443"
    binance_rest_url: str = "https://api.binance.com"
    symbols: str = "BTCUSDT,ETHUSDT,SOLUSDT"
    forex_symbols: str = "EUR_USD,GBP_USD,USD_JPY,XAU_USD"
    oanda_api_key: str = ""
    oanda_account_id: str = ""
    oanda_stream_url: str = "https://stream-fxpractice.oanda.com"
    frame_intervals: str = "250,1000,5000"
    frame_grace_ms: int = 300
    wal_dir: str = "./data/wal"
    batch_size: int = 500
    flush_interval: float = 0.5
    stale_seconds: int = 15


settings = Settings()
