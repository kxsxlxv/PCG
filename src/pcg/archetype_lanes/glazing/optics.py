"""A06 research-only glazing authoring/optics oracle. No PCS1 or Adapter V1 changes."""
from dataclasses import dataclass
from math import sqrt, isfinite
from hashlib import blake2b

@dataclass(frozen=True)
class Profile:
    ior: float
    transmission: float  # normal-path absorption factor per slab, NOT total VLT
    roughness: float
    frame_m: float
    room_depth_m: float
    day_room: float  # relative radiance starting points; not calibrated cd/m2
    night_room: float
    occupancy: float
    room: str
    covering: str

PROFILES = {
    "old_residential": Profile(1.52,.94,.13,.060,3.2,.012,.35,.36,"residential","curtain"),
    "modern_residential": Profile(1.52,.88,.09,.045,4.0,.010,.38,.36,"residential","curtain"),
    "hotel_guest": Profile(1.52,.90,.10,.045,4.5,.012,.38,.58,"guest","blackout"),
    "hotel_lobby": Profile(1.52,.92,.08,.055,7.0,.080,.50,.75,"lobby","none"),
    "retail_storefront": Profile(1.52,.93,.08,.050,6.0,.10,.55,.44,"retail","none"),
    "retail_atrium": Profile(1.52,.85,.10,.065,8.0,.065,.42,.50,"atrium","none"),
    "office_curtain": Profile(1.52,.78,.08,.055,5.5,.010,.40,.12,"office","roller"),
    "office_ribbon": Profile(1.52,.85,.10,.045,4.5,.012,.40,.12,"office","venetian"),
    "office_punched": Profile(1.52,.90,.11,.050,4.0,.014,.40,.12,"office","roller"),
    "garage_service": Profile(1.52,.75,.19,.050,3.0,.008,.24,.15,"service","none"),
}

def slab_rt(cosine: float, ior: float, attenuation: float) -> tuple[float,float]:
    """Unpolarized exact Fresnel, incoherent parallel air/glass/air slab.
    Single wavelength approximation; coatings/IGUs need measured profiles.
    Attenuation is normal-incidence Beer-Lambert transmission in the bulk.
    """
    if not all(map(isfinite,(cosine,ior,attenuation))) or not 1 < ior <= 3 or not 0 <= attenuation <= 1:
        raise ValueError("invalid optical input")
    c = min(1.,max(0.,abs(cosine)))
    if c == 0: return 1.,0.
    ct = sqrt(max(0.,1-(1-c*c)/(ior*ior)))
    rs = ((c-ior*ct)/(c+ior*ct))**2
    rp = ((ior*c-ct)/(ior*c+ct))**2
    a = attenuation**(1/ct)
    # Sum separately for both polarizations (incoherent internal reflections).
    def series(r):
        den = 1-r*r*a*a
        return r+(1-r)**2*r*a*a/den,(1-r)**2*a/den
    sr,st=series(rs); pr,pt=series(rp)
    return (sr+pr)/2,(st+pt)/2

def radiance(profile: Profile, cosine: float, exterior: float, interior: float) -> tuple[float,float]:
    """Returns reflected and transmitted terms before tone mapping; same optics day/night."""
    if not all(isfinite(x) and x >= 0 for x in (exterior,interior)):
        raise ValueError("radiance must be nonnegative and finite")
    r,t=slab_rt(cosine,profile.ior,profile.transmission)
    return r*exterior,t*interior

def occupied(building_id: str, facade_id: str, room_id: str, profile: Profile) -> bool:
    # Not a replacement of existing 24-bit seed ABI. Stable authoring identity.
    key = repr((building_id,facade_id,room_id)).encode("utf-8")
    n=int.from_bytes(blake2b(key,digest_size=8,person=b"A06-room-v1").digest(),"big")
    return n/2**64 < profile.occupancy

def room_tier(projected_short_side_px: float, tier: str) -> str:
    """Quality policy, not renderer timings. Far must never fetch room textures."""
    if tier not in ("Near","Lite","Far") or not isfinite(projected_short_side_px) or projected_short_side_px < 0:
        raise ValueError("invalid tier/footprint")
    if tier=="Far" or projected_short_side_px < 3: return "mean"
    if tier=="Lite" or projected_short_side_px < 12: return "filtered"
    return "parallax"
