"""Constants for the Towngas WeChat H5 integration."""

from __future__ import annotations

DOMAIN = "towngas"
NAME = "港华燃气"

BASE_URL = "https://weixin.towngasvcc.com"
DEFAULT_WECHAT_CLIENT_ID = "pe92a8wechatSU0105"
OAUTH_PATH = "/vcc-oauth/oauth/authorize2"
API_PATH = "/nv1/vcc-cbs"
SIGN_SALT = "hbasesoft.com-prod"

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/126.0.0.0 Safari/537.36 "
    "MicroMessenger/7.0.20.1781 NetType/WIFI WindowsWechat"
)

CONF_CLIENT_ID = "client_id"
CONF_AUTH_CODE = "auth_code"
CONF_ACCESS_TOKEN = "access_token"
CONF_REFRESH_TOKEN = "refresh_token"
CONF_TOKEN_CREATE_TIME = "token_create_time"
CONF_TOKEN_EXPIRES_IN = "token_expires_in"
CONF_ORG_ID = "org_id"
CONF_ORG_CODE = "org_code"
CONF_SUBS_ID = "subs_id"
CONF_SUBS_CODE = "subs_code"
CONF_ACCOUNT_NAME = "account_name"
CONF_ACCOUNTS = "accounts"
CONF_OVERWRITE_NAMES = "overwrite_names"
CONF_SCAN_INTERVAL = "scan_interval"
CONF_TOKEN_REFRESH_INTERVAL = "token_refresh_interval"

DEFAULT_ORG_CODE = "SU0105"
DEFAULT_SCAN_INTERVAL_SECONDS = 1800
DEFAULT_TOKEN_REFRESH_INTERVAL = 1800
MIN_TOKEN_REFRESH_INTERVAL = 300
MAX_TOKEN_REFRESH_INTERVAL = 7140
DEFAULT_HISTORY_LIMIT = 30
BILL_CACHE_LIMIT = 36
BILL_STORAGE_VERSION = 1
HISTORY_PAGE_SIZE = 30
DAILY_USAGE_LOOKBACK_DAYS = 90
DAILY_USAGE_REFRESH_INTERVAL = 6 * 60 * 60
DAILY_USAGE_CACHE_LIMIT = 365
DAILY_USAGE_ATTRIBUTE_LIMIT = 90
DAILY_USAGE_STORAGE_VERSION = 1

AUTH_ERROR_CODES = frozenset({"20001", "40058"})
