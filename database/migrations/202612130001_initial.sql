-- Initial JebiTrade schema. Apply through app.migrate.

CREATE TABLE assets (
	symbol VARCHAR(24) NOT NULL, 
	name VARCHAR(100) NOT NULL, 
	kind VARCHAR(12) NOT NULL, 
	sector VARCHAR(50), 
	currency VARCHAR(3) NOT NULL, 
	PRIMARY KEY (symbol)
);

CREATE INDEX ix_assets_kind ON assets (kind);

CREATE INDEX ix_assets_sector ON assets (sector);

CREATE TABLE profiles (
	display_name VARCHAR(80) NOT NULL, 
	email VARCHAR(254), 
	is_demo BOOLEAN NOT NULL, 
	active BOOLEAN NOT NULL, 
	last_seen TIMESTAMP WITH TIME ZONE NOT NULL, 
	id VARCHAR(36) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id)
);

CREATE INDEX ix_profiles_is_demo ON profiles (is_demo);

CREATE INDEX ix_profiles_last_seen ON profiles (last_seen);

CREATE TABLE ai_predictions (
	symbol VARCHAR(24) NOT NULL, 
	results JSON NOT NULL, 
	id VARCHAR(36) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	user_id VARCHAR(36) NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(symbol) REFERENCES assets (symbol), 
	FOREIGN KEY(user_id) REFERENCES profiles (id) ON DELETE CASCADE
);

CREATE INDEX ix_ai_predictions_user_id ON ai_predictions (user_id);

CREATE TABLE audit_logs (
	actor_id VARCHAR(36), 
	action VARCHAR(50) NOT NULL, 
	target VARCHAR(80) NOT NULL, 
	detail TEXT, 
	id VARCHAR(36) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(actor_id) REFERENCES profiles (id) ON DELETE SET NULL
);

CREATE INDEX ix_audit_logs_action ON audit_logs (action);

CREATE INDEX ix_audit_logs_actor_id ON audit_logs (actor_id);

CREATE TABLE backtest_results (
	symbol VARCHAR(24) NOT NULL, 
	strategy VARCHAR(16) NOT NULL, 
	metrics JSON NOT NULL, 
	id VARCHAR(36) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	user_id VARCHAR(36) NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(symbol) REFERENCES assets (symbol), 
	FOREIGN KEY(user_id) REFERENCES profiles (id) ON DELETE CASCADE
);

CREATE INDEX ix_backtest_results_user_id ON backtest_results (user_id);

CREATE TABLE historical_prices (
	symbol VARCHAR(24) NOT NULL, 
	source VARCHAR(40) NOT NULL, 
	mode VARCHAR(16) NOT NULL, 
	timestamp TIMESTAMP WITH TIME ZONE NOT NULL, 
	open NUMERIC(20, 8) NOT NULL, 
	high NUMERIC(20, 8) NOT NULL, 
	low NUMERIC(20, 8) NOT NULL, 
	close NUMERIC(20, 8) NOT NULL, 
	volume NUMERIC(20, 8), 
	id VARCHAR(36) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (symbol, source, timestamp), 
	FOREIGN KEY(symbol) REFERENCES assets (symbol)
);

CREATE INDEX ix_historical_prices_symbol ON historical_prices (symbol);

CREATE TABLE holdings (
	user_id VARCHAR(36) NOT NULL, 
	symbol VARCHAR(24) NOT NULL, 
	quantity NUMERIC(20, 8) NOT NULL, 
	cost NUMERIC(20, 2) NOT NULL, 
	PRIMARY KEY (user_id, symbol), 
	CONSTRAINT holding_nonnegative CHECK (quantity >= 0 AND cost >= 0), 
	FOREIGN KEY(user_id) REFERENCES profiles (id) ON DELETE CASCADE, 
	FOREIGN KEY(symbol) REFERENCES assets (symbol)
);

CREATE TABLE market_quotes (
	symbol VARCHAR(24) NOT NULL, 
	source VARCHAR(40) NOT NULL, 
	mode VARCHAR(16) NOT NULL, 
	price NUMERIC(20, 8) NOT NULL, 
	timestamp TIMESTAMP WITH TIME ZONE NOT NULL, 
	id VARCHAR(36) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (symbol, source, timestamp), 
	FOREIGN KEY(symbol) REFERENCES assets (symbol)
);

CREATE INDEX ix_market_quotes_symbol ON market_quotes (symbol);

CREATE INDEX ix_market_quotes_timestamp ON market_quotes (timestamp);

CREATE TABLE news_bookmarks (
	article_id VARCHAR(80) NOT NULL, 
	article JSON NOT NULL, 
	id VARCHAR(36) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	user_id VARCHAR(36) NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (user_id, article_id), 
	FOREIGN KEY(user_id) REFERENCES profiles (id) ON DELETE CASCADE
);

CREATE INDEX ix_news_bookmarks_user_id ON news_bookmarks (user_id);

CREATE TABLE orders (
	symbol VARCHAR(24) NOT NULL, 
	side VARCHAR(4) NOT NULL, 
	kind VARCHAR(12) NOT NULL, 
	status VARCHAR(12) NOT NULL, 
	quantity NUMERIC(20, 8) NOT NULL, 
	trigger_price NUMERIC(20, 8), 
	execution_price NUMERIC(20, 8), 
	fee NUMERIC(20, 2) NOT NULL, 
	slippage_bps INTEGER NOT NULL, 
	idempotency_key VARCHAR(80) NOT NULL, 
	filled_at TIMESTAMP WITH TIME ZONE, 
	id VARCHAR(36) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	user_id VARCHAR(36) NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (user_id, idempotency_key), 
	CONSTRAINT order_positive_quantity CHECK (quantity > 0), 
	FOREIGN KEY(symbol) REFERENCES assets (symbol), 
	FOREIGN KEY(user_id) REFERENCES profiles (id) ON DELETE CASCADE
);

CREATE INDEX ix_orders_user_id ON orders (user_id);

CREATE INDEX ix_orders_user_status ON orders (user_id, status);

CREATE TABLE portfolios (
	user_id VARCHAR(36) NOT NULL, 
	cash NUMERIC(20, 2) NOT NULL, 
	capital NUMERIC(20, 2) NOT NULL, 
	realized_pnl NUMERIC(20, 2) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (user_id), 
	CONSTRAINT portfolio_cash_nonnegative CHECK (cash >= 0), 
	FOREIGN KEY(user_id) REFERENCES profiles (id) ON DELETE CASCADE
);

CREATE TABLE price_alerts (
	symbol VARCHAR(24) NOT NULL, 
	condition VARCHAR(16) NOT NULL, 
	threshold NUMERIC(20, 8) NOT NULL, 
	triggered_at TIMESTAMP WITH TIME ZONE, 
	id VARCHAR(36) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	user_id VARCHAR(36) NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (user_id, symbol, condition, threshold), 
	FOREIGN KEY(symbol) REFERENCES assets (symbol), 
	FOREIGN KEY(user_id) REFERENCES profiles (id) ON DELETE CASCADE
);

CREATE INDEX ix_alerts_pending ON price_alerts (user_id, triggered_at);

CREATE INDEX ix_price_alerts_user_id ON price_alerts (user_id);

CREATE TABLE user_settings (
	user_id VARCHAR(36) NOT NULL, 
	theme VARCHAR(8) NOT NULL, 
	slippage_bps INTEGER NOT NULL, 
	email_alerts BOOLEAN NOT NULL, 
	PRIMARY KEY (user_id), 
	FOREIGN KEY(user_id) REFERENCES profiles (id) ON DELETE CASCADE
);

CREATE TABLE watchlists (
	name VARCHAR(50) NOT NULL, 
	id VARCHAR(36) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	user_id VARCHAR(36) NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (user_id, name), 
	FOREIGN KEY(user_id) REFERENCES profiles (id) ON DELETE CASCADE
);

CREATE INDEX ix_watchlists_user_id ON watchlists (user_id);

CREATE TABLE notifications (
	alert_id VARCHAR(36), 
	message VARCHAR(280) NOT NULL, 
	read BOOLEAN NOT NULL, 
	id VARCHAR(36) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	user_id VARCHAR(36) NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (alert_id), 
	FOREIGN KEY(alert_id) REFERENCES price_alerts (id) ON DELETE SET NULL, 
	FOREIGN KEY(user_id) REFERENCES profiles (id) ON DELETE CASCADE
);

CREATE INDEX ix_notifications_user_id ON notifications (user_id);

CREATE INDEX ix_notifications_user_read ON notifications (user_id, read);

CREATE TABLE trades (
	order_id VARCHAR(36) NOT NULL, 
	symbol VARCHAR(24) NOT NULL, 
	side VARCHAR(4) NOT NULL, 
	quantity NUMERIC(20, 8) NOT NULL, 
	price NUMERIC(20, 8) NOT NULL, 
	fee NUMERIC(20, 2) NOT NULL, 
	realized_pnl NUMERIC(20, 2) NOT NULL, 
	id VARCHAR(36) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	user_id VARCHAR(36) NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (order_id), 
	FOREIGN KEY(order_id) REFERENCES orders (id) ON DELETE CASCADE, 
	FOREIGN KEY(symbol) REFERENCES assets (symbol), 
	FOREIGN KEY(user_id) REFERENCES profiles (id) ON DELETE CASCADE
);

CREATE INDEX ix_trades_user_id ON trades (user_id);

CREATE TABLE watchlist_items (
	watchlist_id VARCHAR(36) NOT NULL, 
	symbol VARCHAR(24) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (watchlist_id, symbol), 
	FOREIGN KEY(watchlist_id) REFERENCES watchlists (id) ON DELETE CASCADE, 
	FOREIGN KEY(symbol) REFERENCES assets (symbol)
);

CREATE TABLE transactions (
	trade_id VARCHAR(36) NOT NULL, 
	symbol VARCHAR(24) NOT NULL, 
	kind VARCHAR(4) NOT NULL, 
	quantity NUMERIC(20, 8) NOT NULL, 
	price NUMERIC(20, 8) NOT NULL, 
	amount NUMERIC(20, 2) NOT NULL, 
	fee NUMERIC(20, 2) NOT NULL, 
	id VARCHAR(36) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	user_id VARCHAR(36) NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (trade_id), 
	FOREIGN KEY(trade_id) REFERENCES trades (id) ON DELETE CASCADE, 
	FOREIGN KEY(symbol) REFERENCES assets (symbol), 
	FOREIGN KEY(user_id) REFERENCES profiles (id) ON DELETE CASCADE
);

CREATE INDEX ix_transactions_user_id ON transactions (user_id);

CREATE INDEX ix_transactions_user_time ON transactions (user_id, created_at);

ALTER TABLE public.assets ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.profiles ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.ai_predictions ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.audit_logs ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.backtest_results ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.historical_prices ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.holdings ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.market_quotes ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.news_bookmarks ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.orders ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.portfolios ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.price_alerts ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.user_settings ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.watchlists ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.notifications ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.trades ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.watchlist_items ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.transactions ENABLE ROW LEVEL SECURITY;

-- The API is the write path. Deny PostgREST access even when default grants are present.
DO $$
DECLARE
  role_name text;
  names text := 'profiles,user_settings,assets,market_quotes,historical_prices,portfolios,holdings,orders,trades,transactions,watchlists,watchlist_items,price_alerts,notifications,news_bookmarks,backtest_results,ai_predictions,audit_logs,jebitrade_schema_migrations';
  table_name text;
BEGIN
  FOREACH table_name IN ARRAY string_to_array(names, ',') LOOP
    IF to_regclass(format('public.%I', table_name)) IS NOT NULL THEN
      EXECUTE format('REVOKE ALL ON public.%I FROM PUBLIC', table_name);
      FOREACH role_name IN ARRAY ARRAY['anon', 'authenticated', 'service_role'] LOOP
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = role_name) THEN
          EXECUTE format('REVOKE ALL ON public.%I FROM %I', table_name, role_name);
        END IF;
      END LOOP;
    END IF;
  END LOOP;
END $$;

