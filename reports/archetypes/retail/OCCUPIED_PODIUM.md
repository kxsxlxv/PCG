# Occupied commercial podium — isolated research
Scope: unactivated pure Python research in the A03-owned lane; current Adapter V1 still uses original exact shell. No shared dispatch, Blender or semantic change. Native V2 is pinned independently at 653d3b25a851295c472519235c15b6122ebdd58e. 
Two eligible real archived OSM cases: 53276192 six floors glass centre, 98468697 three floors mall (Stage37 archive fixture). Preserve actual ground footprint, holes, floor count and top, use one occupied lower podium and smaller occupied upper polygon, metric inset respects concavity. Fail closed on party edges, nonflat roof, building:part, fragmented/too small upper polygon, triangle cap. Terrace is an exposed roof partition, NOT accessible terrace: no fictitious access, guards or occupants. Signed volume, directed edge manifold, exact XY coverage/overlap, top, determinism and <=300 actual prototype triangle count tested. No fabricated native image, no full native/semantic integration. 
Next common contract must provide canonical per-section wall IDs/floor intervals and shared roof partition verifier, preserve original data and same geometry shell across all LOD. Commercial panels/glass need coordinated separate semantics; isolated prototype is not final photoreal building.

## Results
Hosted CPU gate [46521105779](https://github.com/kxsxlxv/PCG/actions/runs/46521105779): 130 common + 21 retail tests pass, including 3 research cases. Ownership [46521105677](https://github.com/kxsxlxv/PCG/actions/runs/46521105677) PASS. The same geometry operations independently applied to the original archive (SHA256 c689834c53074cf0029ff2c54ed0ec406e07f6d608af8f5c4e286f7054971a99) give:

| OSM ID | Ground m² | Upper m² | Exposed podium roof m² | Lower/upper floors | Top m | Prototype tris |
|---|---:|---:|---:|---:|---:|---:|
| 53276192 | 870.575 | 631.122 | 239.453 | 2/4 | 27 | 28 |
| 98468697 | 2409.187 | 1627.658 | 781.529 | 2/1 | 13.5 | 140 |

These are triangulated mathematical shells, not cooked native mesh counts. No facade assignment, detailed roof, access, shared ABI or active integration. No inference of actual architectural form. V2 native request remains pinned to earlier geometry revision.
