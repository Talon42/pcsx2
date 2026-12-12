# SMAA 1x reference assets

`reference.glsl` is the [SMAA reference shader][reference] (upstream `SMAA.hlsl`)
with formatting and text encoding normalized. Its copyright and
permission notice also covers the original lookup tables: `area.lut` contains
the 160×560 RG bytes from `Textures/AreaTex.h`, and `search.lut` contains the
64×16 R bytes from `Textures/SearchTex.h`. Both are raw, row-major UNORM bytes.
The renderer expands the tables to the backend's existing RGBA8 format on
upload. The Vulkan glue uses the luma edge, High preset weight, and neighborhood
passes with linear-clamp samplers and no temporal history.

[reference]: https://github.com/iryoku/smaa/tree/71c806a838bdd7d517df19192a20f0c61b3ca29d
