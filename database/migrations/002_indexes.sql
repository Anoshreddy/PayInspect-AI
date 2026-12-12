create index if not exists runs_created_at_idx on runs(created_at desc);
create index if not exists evidence_created_at_idx on evidence(created_at desc);
create index if not exists findings_created_at_idx on findings(created_at desc);
create index if not exists store_orders_created_at_idx on store.orders(created_at desc);
create index if not exists store_products_created_at_idx on store.products(created_at desc);
