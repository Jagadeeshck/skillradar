# Europe map data

`europe.topo.json` is a TopoJSON file of European and nearby countries used by the Companies map. No map tiles, API keys or network calls are involved.

- Source: Natural Earth 1:50m Admin 0 Countries (public domain, https://www.naturalearthdata.com/about/terms-of-use/), via the `world-atlas` 2.x npm package (ISC wrapper).
- Processing: countries selected by name, far-flung overseas parts removed, quantized to 1e4 and re-encoded with `topojson-server`.
- Attribution shown in the UI: "Natural Earth (public domain)".
