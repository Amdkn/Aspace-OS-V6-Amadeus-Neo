-- Arbre Drive synthétique (aucune donnée privée) : racine, Tech/Life/Areas OS, un domaine LD, un cadre Life, des fichiers.
-- Collecte par lots bornés (start / accept / finish), comme la collecte horaire réelle.
do $f$
declare sid text; root jsonb:='{"native_id":"FIXTUREroot000001","parent_id":null,"name":"Fixture V6","kind":"folder","modified_at":"2026-01-01T00:00:00.000Z","mime_type":"application/vnd.google-apps.folder"}';
begin
 insert into aspace_v6.asset(id,provider,scope,native_id,identity_quality,kind) values('asset:fixture-root','google_drive','my_drive_root','FIXTUREroot000001','native_id','folder') on conflict do nothing;
 sid:=aspace_v6.registry_scan_start('FIXTUREroot000001',root);
 perform aspace_v6.registry_scan_accept(sid,'FIXTUREroot000001','[
  {"native_id":"FIXTUREtech000001","parent_id":"FIXTUREroot000001","name":"Tech OS","kind":"folder","modified_at":"2026-01-01T00:00:00.000Z","mime_type":"application/vnd.google-apps.folder"},
  {"native_id":"FIXTURElife000001","parent_id":"FIXTUREroot000001","name":"Life OS","kind":"folder","modified_at":"2026-01-01T00:00:00.000Z","mime_type":"application/vnd.google-apps.folder"},
  {"native_id":"FIXTUREarea000001","parent_id":"FIXTUREroot000001","name":"Areas OS","kind":"folder","modified_at":"2026-01-01T00:00:00.000Z","mime_type":"application/vnd.google-apps.folder"},
  {"native_id":"FIXTUREindx000001","parent_id":"FIXTUREroot000001","name":"00 — Index","kind":"file","modified_at":"2026-01-01T00:00:00.000Z","mime_type":"text/markdown"}]'::jsonb);
 perform aspace_v6.registry_scan_accept(sid,'FIXTUREtech000001','[{"native_id":"FIXTUREtdoc000001","parent_id":"FIXTUREtech000001","name":"Tech note","kind":"file","modified_at":"2026-01-01T00:00:00.000Z","mime_type":"text/markdown"}]'::jsonb);
 perform aspace_v6.registry_scan_accept(sid,'FIXTURElife000001','[{"native_id":"FIXTURElfw0000001","parent_id":"FIXTURElife000001","name":"21_Ikigai_Orville","kind":"folder","modified_at":"2026-01-01T00:00:00.000Z","mime_type":"application/vnd.google-apps.folder"}]'::jsonb);
 perform aspace_v6.registry_scan_accept(sid,'FIXTUREarea000001','[{"native_id":"FIXTUREld01000001","parent_id":"FIXTUREarea000001","name":"LD01 — Book — SOB Business Pulse","kind":"folder","modified_at":"2026-01-01T00:00:00.000Z","mime_type":"application/vnd.google-apps.folder"}]'::jsonb);
 perform aspace_v6.registry_scan_accept(sid,'FIXTURElfw0000001','[{"native_id":"FIXTURElfd0000001","parent_id":"FIXTURElfw0000001","name":"Contrat.md","kind":"file","modified_at":"2026-01-01T00:00:00.000Z","mime_type":"text/markdown"}]'::jsonb);
 perform aspace_v6.registry_scan_accept(sid,'FIXTUREld01000001','[{"native_id":"FIXTUREldd0000001","parent_id":"FIXTUREld01000001","name":"OwnerBook.md","kind":"file","modified_at":"2026-01-01T00:00:00.000Z","mime_type":"text/markdown"}]'::jsonb);
 raise notice 'FIXTURE %', aspace_v6.registry_scan_finish(sid);
end $f$;
