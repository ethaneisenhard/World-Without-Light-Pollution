CREATE TABLE IF NOT EXISTS tasks (
  owner TEXT NOT NULL, id TEXT NOT NULL, version INTEGER NOT NULL,
  data TEXT NOT NULL, PRIMARY KEY(owner,id)
);
CREATE TABLE IF NOT EXISTS orders (
  owner TEXT NOT NULL, id TEXT NOT NULL, sku TEXT NOT NULL, amount INTEGER NOT NULL CHECK(amount>0),
  day TEXT NOT NULL, state TEXT NOT NULL DEFAULT 'reserved', session TEXT UNIQUE,
  url TEXT, PRIMARY KEY(owner,id)
);
CREATE INDEX IF NOT EXISTS orders_day ON orders(owner,day,state);
