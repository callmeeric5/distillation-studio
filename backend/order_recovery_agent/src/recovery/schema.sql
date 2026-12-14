CREATE TABLE IF NOT EXISTS orders(
 id TEXT PRIMARY KEY, version INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS shipments(
 oid TEXT REFERENCES orders, id TEXT, item TEXT NOT NULL, sku TEXT NOT NULL,
 qty INTEGER NOT NULL, status TEXT NOT NULL, eta TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1,
 PRIMARY KEY(oid,id), UNIQUE(oid,item)
);
CREATE TABLE IF NOT EXISTS inventory(
 world TEXT, site TEXT, sku TEXT, available INTEGER CHECK(available>=0),
 ready TEXT NOT NULL, fee INTEGER CHECK(fee>=0), version INTEGER NOT NULL,
 PRIMARY KEY(world,site,sku)
);
CREATE TABLE IF NOT EXISTS cases(
 id TEXT PRIMARY KEY, oid TEXT REFERENCES orders, world TEXT NOT NULL, state TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS events(
 cid TEXT REFERENCES cases, seq INTEGER, ts REAL, name TEXT, actor TEXT, summary TEXT,
 data TEXT, PRIMARY KEY(cid,seq)
);
CREATE TABLE IF NOT EXISTS proposals(
 cid TEXT REFERENCES cases, version INTEGER, body TEXT NOT NULL, digest TEXT NOT NULL,
 PRIMARY KEY(cid,version)
);
CREATE TABLE IF NOT EXISTS approvals(
 cid TEXT, version INTEGER, digest TEXT, actor TEXT, approved INTEGER, ts REAL,
 PRIMARY KEY(cid,version), FOREIGN KEY(cid,version) REFERENCES proposals
);
CREATE TABLE IF NOT EXISTS actions(
 key TEXT PRIMARY KEY, cid TEXT, version INTEGER, status TEXT, attempts INTEGER DEFAULT 0,
 receipt TEXT, error TEXT, UNIQUE(cid,version), FOREIGN KEY(cid,version) REFERENCES approvals
);
CREATE TABLE IF NOT EXISTS reservations(
 id TEXT PRIMARY KEY, key TEXT UNIQUE REFERENCES actions, oid TEXT, shipment TEXT, item TEXT,
 sku TEXT, site TEXT, qty INTEGER CHECK(qty=1), fee INTEGER CHECK(fee=0), ready TEXT,
 UNIQUE(oid,item), FOREIGN KEY(oid,item) REFERENCES shipments(oid,item)
);

CREATE TABLE IF NOT EXISTS carrier_slots(
 world TEXT, site TEXT, action TEXT NOT NULL CHECK(action IN ('expedite','redirect')),
 available INTEGER NOT NULL CHECK(available>=0), ready TEXT NOT NULL,
 cost INTEGER NOT NULL CHECK(cost>=0), version INTEGER NOT NULL,
 PRIMARY KEY(world,site)
);
CREATE TABLE IF NOT EXISTS budgets(
 world TEXT PRIMARY KEY, remaining INTEGER NOT NULL CHECK(remaining>=0),
 version INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS delivery_changes(
 id TEXT PRIMARY KEY, key TEXT UNIQUE REFERENCES actions, oid TEXT, shipment TEXT, item TEXT,
 sku TEXT, site TEXT, qty INTEGER CHECK(qty=1), fee INTEGER CHECK(fee=0), ready TEXT,
 action TEXT NOT NULL CHECK(action IN ('expedite','redirect')), cost INTEGER NOT NULL CHECK(cost>=0),
 UNIQUE(oid,item), FOREIGN KEY(oid,shipment) REFERENCES shipments(oid,id)
);
CREATE TRIGGER IF NOT EXISTS no_double_pickup BEFORE INSERT ON reservations
 WHEN EXISTS(SELECT 1 FROM delivery_changes WHERE oid=NEW.oid AND item=NEW.item)
 BEGIN SELECT RAISE(ABORT,'delivery already booked'); END;
CREATE TRIGGER IF NOT EXISTS no_double_delivery BEFORE INSERT ON delivery_changes
 WHEN EXISTS(SELECT 1 FROM reservations WHERE oid=NEW.oid AND item=NEW.item)
 BEGIN SELECT RAISE(ABORT,'pickup already reserved'); END;
