# Overpass queries (run against https://overpass-api.de/api/interpreter on 26 Nov 2026)

Lockers:
```
[out:json][timeout:300];area["ISO3166-1"="DE"][admin_level=2]->.de;(nwr["amenity"="parcel_locker"](area.de););out center tags;
```

Candidate hosts:
```
[out:json][timeout:900];area["ISO3166-1"="DE"][admin_level=2]->.de;(nwr["shop"~"^(supermarket|chemist|doityourself)$"](area.de);nwr["amenity"="fuel"](area.de);nwr["railway"="station"](area.de););out center tags;
```
