INSERT INTO `user` (id, department, position, name, user_id, password)
SELECT 1, 'SSAFY', CONVERT(0xEAB590EC9CA1EC839D USING utf8mb4), CONVERT(0xED998DEAB8B8EB8F99 USING utf8mb4), 'test-1', CONVERT(0x243261243130246E50424737484C4236377A486C3777304A584541634F2F6C36712F4665505655426E6F554C692E5636427351625661506A484C7243 USING utf8mb4)
FROM dual
WHERE NOT EXISTS (SELECT 1 FROM `user` WHERE id = 1);

INSERT INTO conference_category (id, name)
SELECT 1, CONVERT(0xEC9785EBACB4 USING utf8mb4) FROM dual
WHERE NOT EXISTS (SELECT 1 FROM conference_category WHERE id = 1);

INSERT INTO conference_category (id, name)
SELECT 2, CONVERT(0xEAB590EC9CA1 USING utf8mb4) FROM dual
WHERE NOT EXISTS (SELECT 1 FROM conference_category WHERE id = 2);

INSERT INTO conference_category (id, name)
SELECT 3, CONVERT(0xEAB8B0ED8380 USING utf8mb4) FROM dual
WHERE NOT EXISTS (SELECT 1 FROM conference_category WHERE id = 3);

INSERT INTO conference (id, owner_id, conference_category, call_start_time, call_end_time, thumbnail_url, title, description, is_active)
SELECT 1, 1, 1, '2026-07-10 10:00:00', '2026-07-10 11:00:00', '', CONVERT(0xEB8DB0EC9DBCEBA6AC20EBAFB8ED8C85 USING utf8mb4), CONVERT(0xED8C8020EC9785EBACB420ECA784ED968920EC8381ED99A9EC9D8420EAB3B5EC9CA0ED95A9EB8B88EB8BA42E USING utf8mb4), false
FROM dual
WHERE NOT EXISTS (SELECT 1 FROM conference WHERE id = 1);

INSERT INTO conference (id, owner_id, conference_category, call_start_time, call_end_time, thumbnail_url, title, description, is_active)
SELECT 2, 1, 2, '2026-07-12 14:00:00', NULL, '', CONVERT(0xEC958CEAB3A0EBA6ACECA69820EC8AA4ED84B0EB9494 USING utf8mb4), CONVERT(0xEBACB8ECA09C20ED95B4EAB2B020ECA084EB9EB5EC9D8420ED95A8EABB9820ED9599EC8AB5ED95A9EB8B88EB8BA42E USING utf8mb4), true
FROM dual
WHERE NOT EXISTS (SELECT 1 FROM conference WHERE id = 2);

INSERT INTO conference (id, owner_id, conference_category, call_start_time, call_end_time, thumbnail_url, title, description, is_active)
SELECT 3, 1, 3, '2026-07-13 20:00:00', '2026-07-13 21:30:00', '', CONVERT(0xED9A8CEAB3A020ED9A8CEC9D98 USING utf8mb4), CONVERT(0xECA780EB829C20EC8AA4ED9484EBA6B0ED8AB8EBA5BC20ED9A8CEAB3A0ED9598EAB3A020EAB09CEC84A0ECA090EC9D8420ECA095EBA6ACED95A9EB8B88EB8BA42E USING utf8mb4), false
FROM dual
WHERE NOT EXISTS (SELECT 1 FROM conference WHERE id = 3);

INSERT INTO user_conference (id, conference_id, user_id)
SELECT 1, 2, 1 FROM dual
WHERE NOT EXISTS (SELECT 1 FROM user_conference WHERE id = 1);

INSERT INTO conference_history (id, conference_id, user_id, action, inserted_time)
SELECT 1, 1, 1, 0, '2026-07-10 10:00:00' FROM dual
WHERE NOT EXISTS (SELECT 1 FROM conference_history WHERE id = 1);

INSERT INTO conference_history (id, conference_id, user_id, action, inserted_time)
SELECT 2, 1, 1, 1, '2026-07-10 11:00:00' FROM dual
WHERE NOT EXISTS (SELECT 1 FROM conference_history WHERE id = 2);

INSERT INTO conference_history (id, conference_id, user_id, action, inserted_time)
SELECT 3, 3, 1, 0, '2026-07-13 20:00:00' FROM dual
WHERE NOT EXISTS (SELECT 1 FROM conference_history WHERE id = 3);
