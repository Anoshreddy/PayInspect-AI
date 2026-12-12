-- Idempotent ChaiCart product seed for Neon/PostgreSQL.
insert into store.products (id, payload)
values
('01', $$ {"id":"01","name":"Nilgiri Frost","category":"Black tea","price_paise":78000,"description":"A brisk high-grown tea with citrus lift.","sku":"CC-NF-01","stock":24} $$::jsonb),
('02', $$ {"id":"02","name":"Monsoon Oolong","category":"Oolong tea","price_paise":92000,"description":"Floral, rounded and quietly complex.","sku":"CC-MO-02","stock":18} $$::jsonb),
('03', $$ {"id":"03","name":"Kumaon Breakfast","category":"Black tea","price_paise":69000,"description":"Malt, honey and a clean finish.","sku":"CC-KB-03","stock":30} $$::jsonb),
('04', $$ {"id":"04","name":"Saffron Masala","category":"Chai blend","price_paise":56000,"description":"A warming blend of spice and saffron.","sku":"CC-SM-04","stock":25} $$::jsonb),
('05', $$ {"id":"05","name":"Cedarwood Roast","category":"Coffee","price_paise":88000,"description":"Dark chocolate and cedar in a slow roast.","sku":"CC-CR-05","stock":21} $$::jsonb),
('06', $$ {"id":"06","name":"Estate No. 4","category":"Coffee","price_paise":96000,"description":"Stone fruit acidity and toasted almond.","sku":"CC-EN-06","stock":16} $$::jsonb),
('07', $$ {"id":"07","name":"Darjeeling Spring","category":"Green tea","price_paise":84000,"description":"Fresh garden notes and a long finish.","sku":"CC-DS-07","stock":20} $$::jsonb),
('08', $$ {"id":"08","name":"Cocoa Husk Tisane","category":"Herbal","price_paise":52000,"description":"Soft cacao aroma with no caffeine.","sku":"CC-CH-08","stock":19} $$::jsonb)
on conflict (id) do nothing;
