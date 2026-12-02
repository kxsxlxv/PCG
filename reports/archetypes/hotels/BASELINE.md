# A02 hotel baseline audit — DESIGN (not native acceptance)
Starting PCG 33c5db0800a2a192d8833da1e61e87d4274b0e4f; UNIGINE df71c13bade1748cfc483f5ea907c1d8db17f211. Scope hotel only; private_guesthouse remains house.
- [User photo reference folder](https://drive.google.com/drive/folders/1eiIqjiWbU-UpBJX3KZuxU_4nqgKfHumc): all 26 inspected as contact sheet, 25 distinct SHA256 (images (9).jpg = images (10).jpg). Original copyright/license not established; no private image files copied to repository. Photo identities, dimensions and era not asserted from appearance alone.
- [Archived native baseline contact sheet](https://drive.google.com/file/d/1LNsG1LikULvREiQugCVgxgxQPMyB531c/view), [release cases](https://drive.google.com/file/d/1sZeR64KQqVO9RliV65aGrKJpTNlEGp5v/view). Archived images, not new same-camera runs at integration SHA. Near triangle counts are archive labels, not new measurements.
- Actual code: adler.plan routes house to house_design but all other uses share WINDOWS/profile and same floor rhythm; adler.attachments emits modules from archetype tokens; export_adler uses same shell, only houses get stepped/annex massing; generic balcony_access picks one opening per retained deck. Roof and LUT shared paths locked.
## Reference matrix
| subtype | photo files (user folder) | architectural evidence | baseline archive Near | planned distinct grammar |
|---|---|---|---|---|
| family_inn | 25052022105551712.jpg; caption (7).jpg | hip roofs, warm plaster, galleries and narrow piers | 352 | deep eaves retained, coherent gallery stacks, small sheltered entry |
| resort_room_wing | AZX4BKbPfte8zjO1XU5jww.jpg; AZX2npWudMev6kZmwkm9uw.jpg | horizontal wings, repetitive guest rooms, shaded balconies | 454–2196 | wider aligned room bays, ground lobby and porte-cochere, grouped deck stacks |
| panoramic_hotel | caption (3).jpg; 6080463.webp | glass balanced with opaque vertical bays, crown | 172 | larger glass panes with pier rhythm, clear entry, more opaque service facade |
| terraced_aparthotel | 671196db5c4542d54780d4480f50efef.jpg; AZX2nyPMdE6YRDA4OblhuQ.jpg | layered balcony/terrace slabs, projecting wings | 962–1314 | paired room decks, candidate upper setback within GIS; no active shell yet |
| sanatorium_gallery | bde9bdcb1dcfaa7d27ac794d41ba73b0.jpg; images (2).jpg; caption (2).jpg | long continuous bands, repeated room bays, older-stock towers | 894–1440 | gallery stacks, service side, opaque plinth/crown; age prior requires material consumer |
| urban_boutique_hotel | 326-auto-404-2-d96bb8df.webp; images.jpg; hotel_503946_cd046c9ead06d849470d2db393d30aa2.jpg | framed glass, stone cladding, taller public entry, arched precedents | 208–388 | restrained room glazing, vertical frames and wider lobby, compact canopy |
Night examples images (9)/(10).jpg and 1a8b45a50b7b8fe8a628b6896d0b8c79.jpg show warm localized illumination, not uniform lit windows. No photo is evidence of exact GIS match. No brand/signage reproduced.
## Existing real OSM seed set (10 unique IDs, all hotel; not new acceptance)
| subtype | IDs | observed floors |
|---|---|---|
| family_inn | osm:way:725235321 | 4 |
| resort_room_wing | osm:way:207637471, osm:way:80186697 | 8,3 |
| panoramic_hotel | osm:way:207637526 | 8 |
| terraced_aparthotel | osm:way:260633950, osm:way:207637857 | 8,8 |
| sanatorium_gallery | osm:way:260633951, osm:way:207638211 | 8,9 |
| urban_boutique_hotel | osm:relation:538592, osm:way:272265259 | 5,2 |
All ten have observed building levels in the archived tags; heights must be tracked separately (not inferred as observed). The courtyard relation tests hole preservation. © OpenStreetMap contributors. Source inventory hotel=389, larger stratified selection not yet performed; family/panoramic only one archived case each.
## Iteration 1
Owned grammar implements canonical facade plan with public ground-floor apertures, room bay profiles, service side, grouped collision-checked attachments and atomic entrance. Material appearance intent is metadata only; upper setback is a candidate not active geometry. Existing allocator should drop whole assemblies, not partial canopy or balcony stack. No changes to shared paths, no automatic dispatch, no production assets. Need coordinator review of per-floor aperture encoding, ground glass semantics, assembly budgeting, shell hook, shared native harness. No actual Near/Lite/Far mesh or visual pass claimed yet.
