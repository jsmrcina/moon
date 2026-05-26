"""
2D Sun / Earth / Moon model showing moon phases.

Top-down view. The Sun is far to the left so its light arrives nearly parallel
from the left. The Moon orbits the Earth; its phase as seen from Earth is
computed from the Sun-Earth-Moon angle and rendered in a small inset panel.
"""

import asyncio
import math
import sys
import pygame

WIDTH, HEIGHT = 1280, 720
FPS = 60

BG          = (8, 8, 20)
SUN_COLOR   = (255, 215, 90)
SUN_GLOW    = (255, 180, 60)
EARTH_LIT   = (90, 150, 230)
EARTH_DARK  = (15, 30, 60)
MOON_LIT    = (230, 230, 220)
MOON_DARK   = (35, 35, 45)
ORBIT       = (60, 60, 90)
TEXT        = (220, 220, 230)
PANEL_BG    = (20, 20, 40)
PANEL_EDGE  = (80, 80, 110)
VIEWER_CLR  = (255, 90, 90)
SHADOW_CLR  = (0, 0, 0, 150)        # umbra fill (RGBA)
PENUMBRA    = (0, 0, 0, 60)         # penumbra fill
ECLIPSE_HI  = (255, 80, 80)
ECLIPSE_RED = (180, 60, 50)         # blood-moon tint
SKY_DAY     = (110, 170, 230)
SKY_NIGHT   = (10, 14, 35)

SYNODIC_DAYS = 29.530589        # length of a synodic month in days
MONTH_REAL_SECONDS = 60.0       # how long the 1-month sim takes in wall time

SUN_POS    = (100, HEIGHT // 2)
SUN_RADIUS = 60
EARTH_POS  = (WIDTH // 2 + 110, HEIGHT // 2)
EARTH_RADIUS = 44
MOON_RADIUS  = 22      # slightly enlarged so the Moon's umbra can reach Earth
ORBIT_RADIUS = 220


def draw_half_lit_body(surface, center, radius, lit_color, dark_color, light_angle):
    """
    Draw a circular body whose lit hemisphere faces `light_angle` (radians,
    measured from +x axis, math convention but in screen coords y grows down).
    The hemisphere centered on `light_angle` is lit; the opposite is dark.
    """
    cx, cy = center
    # Dark full disk first.
    pygame.draw.circle(surface, dark_color, (int(cx), int(cy)), radius)

    # Lit half: a semicircle whose flat edge is perpendicular to light_angle.
    # Build a polygon approximating the lit semicircle.
    points = []
    # Perpendicular to light direction, sweeping the lit half.
    start = light_angle - math.pi / 2
    steps = 40
    for i in range(steps + 1):
        a = start + math.pi * i / steps
        points.append((cx + radius * math.cos(a), cy + radius * math.sin(a)))
    pygame.draw.polygon(surface, lit_color, points)


def umbra_cone(sun_pos, sun_r, body_pos, body_r):
    """
    Geometry of the umbra (total-shadow cone) cast by `body` lit by `sun`.

    Returns (triangle_pts, axis_unit, perp_unit, apex_dist, base_along_axis)
    where:
      - triangle_pts: 3 points (body silhouette top, apex, body silhouette
        bottom) suitable for drawing the umbra as a filled triangle.
      - axis_unit: unit vector from sun toward body (also direction shadow
        points).
      - perp_unit: unit vector perpendicular to axis.
      - apex_dist: distance from body center to the umbra's apex along axis.
      - base_along_axis: 0 (the umbra starts at the body).
    """
    sx, sy = sun_pos
    bx, by = body_pos
    dx, dy = bx - sx, by - sy
    D = math.hypot(dx, dy)
    if D < 1 or sun_r <= body_r:
        return None
    ux, uy = dx / D, dy / D
    px, py = -uy, ux
    apex_dist = D * body_r / (sun_r - body_r)
    apex = (bx + ux * apex_dist, by + uy * apex_dist)
    p1 = (bx + body_r * px, by + body_r * py)
    p2 = (bx - body_r * px, by - body_r * py)
    return {
        "tri":   [p1, apex, p2],
        "axis":  (ux, uy),
        "perp":  (px, py),
        "apex":  apex_dist,
        "body":  (bx, by),
        "body_r": body_r,
    }


def penumbra_quad(sun_pos, sun_r, body_pos, body_r, length=1600):
    """
    Approximate penumbra (partial shadow) as a diverging quadrilateral
    extending behind the body. Used purely for visualization.
    """
    sx, sy = sun_pos
    bx, by = body_pos
    dx, dy = bx - sx, by - sy
    D = math.hypot(dx, dy)
    if D < 1:
        return None
    ux, uy = dx / D, dy / D
    px, py = -uy, ux
    # External tangent direction: line from (sun + r_s * perp) to
    # (body + r_b * perp). After body it continues diverging.
    # The two penumbra-edge lines diverge from a virtual focus between sun
    # and body.  We just compute the slope.
    # Top edge:
    sx_top, sy_top = sx + sun_r * px, sy + sun_r * py
    bx_top, by_top = bx + body_r * px, by + body_r * py
    tx, ty = bx_top - sx_top, by_top - sy_top
    tlen = math.hypot(tx, ty)
    if tlen < 1:
        return None
    tx, ty = tx / tlen, ty / tlen
    far_top = (bx_top + tx * length, by_top + ty * length)
    # Bottom edge:
    sx_bot, sy_bot = sx - sun_r * px, sy - sun_r * py
    bx_bot, by_bot = bx - body_r * px, by - body_r * py
    tx2, ty2 = bx_bot - sx_bot, by_bot - sy_bot
    t2len = math.hypot(tx2, ty2)
    tx2, ty2 = tx2 / t2len, ty2 / t2len
    far_bot = (bx_bot + tx2 * length, by_bot + ty2 * length)
    return [(bx_top, by_top), far_top, far_bot, (bx_bot, by_bot)]


def umbra_radius_at(cone, point):
    """
    Given an umbra cone dict and a query point, return:
      (along_axis_distance, perp_distance, umbra_radius_at_that_along).
    along is measured from the body center along the shadow axis (positive
    means inside the shadow region).  umbra_radius linearly tapers from
    body_r at along=0 to 0 at along=apex_dist.  Beyond apex, returns 0.
    """
    bx, by = cone["body"]
    ux, uy = cone["axis"]
    dx, dy = point[0] - bx, point[1] - by
    along = dx * ux + dy * uy
    perp  = abs(dx * (-uy) + dy * ux)
    if along <= 0 or along >= cone["apex"]:
        return along, perp, 0.0
    r = cone["body_r"] * (1.0 - along / cone["apex"])
    return along, perp, r


def ray_hits_circle(origin, direction, center, radius):
    """
    Ray-circle intersection.  origin + t*direction (t>=0) hits circle?
    Returns the smallest non-negative t, or None.  `direction` need not
    be unit length.
    """
    ox, oy = origin
    dx, dy = direction
    cx, cy = center
    fx, fy = ox - cx, oy - cy
    a = dx * dx + dy * dy
    b = 2 * (fx * dx + fy * dy)
    c = fx * fx + fy * fy - radius * radius
    disc = b * b - 4 * a * c
    if disc < 0 or a == 0:
        return None
    s = math.sqrt(disc)
    t1 = (-b - s) / (2 * a)
    t2 = (-b + s) / (2 * a)
    for t in (t1, t2):
        if t >= 0:
            return t
    return None


def draw_moon_disk(surface, center, r, phase, lit_color=MOON_LIT,
                   dark_color=MOON_DARK):
    """
    Draw the Moon at `center` with radius `r` showing the given phase angle
    (Sun-Earth-Moon angle in radians, 0=new, pi=full).
    """
    cx, cy = center
    cx, cy = int(cx), int(cy)
    k = (1 - math.cos(phase)) / 2
    waxing = (math.sin(phase) >= 0)
    pygame.draw.circle(surface, dark_color, (cx, cy), r)

    # Full moon: fill the whole disk (avoid polygon-edge artifacts at the
    # exact phase=pi boundary).
    if k >= 0.999:
        pygame.draw.circle(surface, lit_color, (cx, cy), r)
        pygame.draw.circle(surface, (90, 90, 110), (cx, cy), r, width=1)
        return k

    term_x = r * math.cos(phase)
    steps = 60
    pts = []
    if waxing:
        for i in range(steps + 1):
            a = -math.pi / 2 + math.pi * i / steps
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
        for i in range(steps + 1):
            a = math.pi / 2 - math.pi * i / steps
            pts.append((cx + term_x * math.cos(a), cy + r * math.sin(a)))
    else:
        for i in range(steps + 1):
            a = math.pi / 2 + math.pi * i / steps
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
        for i in range(steps + 1):
            a = 3 * math.pi / 2 - math.pi * i / steps
            pts.append((cx + term_x * math.cos(a), cy + r * math.sin(a)))

    if k > 0.001:
        pygame.draw.polygon(surface, lit_color, pts)
    pygame.draw.circle(surface, (90, 90, 110), (cx, cy), r, width=1)
    return k


def draw_sky_panel(surface, rect, viewer_zenith, sun_dir, sun_dist,
                   moon_dir, moon_dist, phase, lunar_eclipse, solar_eclipse,
                   solar_coverage):
    """
    Draw a half-dome "sky from viewer" panel.

    `viewer_zenith`, `sun_dir`, `moon_dir` are unit vectors in world (screen)
    coordinates. Sun/moon are placed in the panel by angle from zenith;
    objects with angle > 90° (below horizon) are not drawn.
    """
    # Frame.
    pygame.draw.rect(surface, PANEL_BG, rect, border_radius=10)
    pygame.draw.rect(surface, PANEL_EDGE, rect, width=2, border_radius=10)

    pad = 14
    dome_r = min(rect.width - 2 * pad, (rect.height - 2 * pad) * 2) // 2
    cx = rect.centerx
    horizon_y = rect.bottom - pad - 4
    # Day/night background fill inside the dome region.
    dome_rect = pygame.Rect(cx - dome_r, horizon_y - dome_r, 2 * dome_r, 2 * dome_r)
    # Sun altitude from zenith (used to color sky)
    zx, zy = viewer_zenith
    sx, sy = sun_dir
    cos_sun_z = zx * sx + zy * sy
    sun_alt = math.degrees(math.acos(max(-1, min(1, cos_sun_z))))  # 0=zenith
    if sun_alt < 90:
        # Day - blend sky toward bright blue
        t = max(0.0, 1 - sun_alt / 90.0)
        sky = (
            int(SKY_NIGHT[0] + (SKY_DAY[0] - SKY_NIGHT[0]) * t),
            int(SKY_NIGHT[1] + (SKY_DAY[1] - SKY_NIGHT[1]) * t),
            int(SKY_NIGHT[2] + (SKY_DAY[2] - SKY_NIGHT[2]) * t),
        )
    else:
        sky = SKY_NIGHT

    # Draw the half-dome (clip a circle to above horizon).
    dome_surf = pygame.Surface((2 * dome_r, 2 * dome_r), pygame.SRCALPHA)
    pygame.draw.circle(dome_surf, sky, (dome_r, dome_r), dome_r)
    # Mask off bottom half.
    pygame.draw.rect(dome_surf, (0, 0, 0, 0),
                     pygame.Rect(0, dome_r, 2 * dome_r, dome_r))
    surface.blit(dome_surf, (cx - dome_r, horizon_y - dome_r))
    # Horizon line.
    pygame.draw.line(surface, (160, 130, 80),
                     (cx - dome_r, horizon_y), (cx + dome_r, horizon_y), 2)

    def to_sky(obj_dir):
        # Returns (x, y, theta_from_zenith_deg) or None if below horizon.
        ox, oy = obj_dir
        cos_t = zx * ox + zy * oy
        cos_t = max(-1.0, min(1.0, cos_t))
        theta = math.acos(cos_t)             # 0..pi
        if theta > math.pi / 2 + 1e-3:
            return None
        # Signed sin via 2D cross (zenith × obj). y is down, so x-cross-y
        # left-handed; use atan2 form for a signed sine in [-1,1].
        sign = zx * oy - zy * ox             # >0 means object is "right of zenith"
        sin_signed = math.sin(theta) * (1 if sign >= 0 else -1)
        x = cx + sin_signed * dome_r
        y = horizon_y - math.cos(theta) * dome_r
        return x, y, math.degrees(theta)

    sun_p = to_sky(sun_dir)
    moon_p = to_sky(moon_dir)

    # Draw sun.
    sun_panel_r = max(8, int(14 * (1 - sun_alt / 180.0)))  # constant-ish size
    sun_panel_r = 14
    if sun_p:
        sx_p, sy_p, _ = sun_p
        # Glow.
        glow_surf = pygame.Surface((60, 60), pygame.SRCALPHA)
        pygame.draw.circle(glow_surf, (*SUN_GLOW, 60), (30, 30), 26)
        pygame.draw.circle(glow_surf, (*SUN_GLOW, 100), (30, 30), 18)
        surface.blit(glow_surf, (sx_p - 30, sy_p - 30))
        pygame.draw.circle(surface, SUN_COLOR, (int(sx_p), int(sy_p)),
                           sun_panel_r)

    # Draw moon (with phase). If lunar eclipse, tint red.
    moon_panel_r = 12
    if moon_p:
        mx_p, my_p, _ = moon_p
        if lunar_eclipse:
            # During lunar eclipse the whole disk shows, but reddened.
            pygame.draw.circle(surface, ECLIPSE_RED,
                               (int(mx_p), int(my_p)), moon_panel_r)
            pygame.draw.circle(surface, (90, 30, 30),
                               (int(mx_p), int(my_p)), moon_panel_r, width=1)
        else:
            draw_moon_disk(surface, (mx_p, my_p), moon_panel_r, phase)

    # Solar eclipse overlay (moon over sun) — draw an extra dark disk if the
    # viewer's solar coverage > 0.
    if sun_p and solar_coverage > 0.0:
        sx_p, sy_p, _ = sun_p
        # Place an occluding dark disk over the sun, sized by coverage.
        occ_r = int(sun_panel_r * min(1.2, 0.5 + solar_coverage))
        pygame.draw.circle(surface, (20, 20, 30),
                           (int(sx_p), int(sy_p)), occ_r)
        if solar_coverage >= 0.99:
            # Corona ring during totality.
            pygame.draw.circle(surface, (240, 220, 160),
                               (int(sx_p), int(sy_p)), occ_r + 4, width=2)

    # Labels for below-horizon bodies.
    note_y = rect.bottom - 16
    if sys.platform in ("emscripten", "wasi"):
        note_font = pygame.font.Font(None, 17)
    else:
        try:
            note_font = pygame.font.SysFont("consolas,menlo,monospace", 13)
            if note_font.size("A")[0] <= 0:
                raise RuntimeError
        except Exception:
            note_font = pygame.font.Font(None, 17)
    notes = []
    if sun_p is None:
        notes.append("Sun below horizon (night)")
    if moon_p is None:
        notes.append("Moon below horizon")
    for i, n in enumerate(notes):
        surface.blit(note_font.render(n, True, (180, 180, 200)),
                     (rect.left + 10, note_y - (len(notes) - 1 - i) * 15))


def phase_name(phase):
    """Return human-readable phase name given Sun-Earth-Moon phase angle."""
    deg = math.degrees(phase) % 360
    # 8 named phases, each ~45 degrees wide, centered on the cardinal phases.
    names = [
        (0,    "New Moon"),
        (45,   "Waxing Crescent"),
        (90,   "First Quarter"),
        (135,  "Waxing Gibbous"),
        (180,  "Full Moon"),
        (225,  "Waning Gibbous"),
        (270,  "Last Quarter"),
        (315,  "Waning Crescent"),
        (360,  "New Moon"),
    ]
    # Snap to nearest cardinal within 8 degrees, otherwise pick the in-between.
    for center, name in names:
        if abs(deg - center) <= 8 or abs(deg - center - 360) <= 8:
            return name
    # Between centers
    for i in range(len(names) - 1):
        if names[i][0] < deg < names[i + 1][0]:
            return names[i + 1][1] if (deg - names[i][0]) > 22.5 else names[i][1]
    return "-"


def main():
    asyncio.run(_main())


async def _main():
    print("[_main] init pygame", flush=True)
    pygame.init()
    pygame.display.set_caption("Sun / Earth / Moon — Phase Simulator")
    screen = pygame.display.set_mode((WIDTH, HEIGHT))
    print(f"[_main] display set {WIDTH}x{HEIGHT}", flush=True)
    clock = pygame.time.Clock()
    IN_BROWSER = sys.platform in ("emscripten", "wasi")

    def make_font(size, bold=False):
        if IN_BROWSER:
            return pygame.font.Font(None, size + 4)
        try:
            f = pygame.font.SysFont("consolas,menlo,monospace", size, bold=bold)
            if f is None or f.size("A")[0] <= 0:
                raise RuntimeError("bad sysfont")
            return f
        except Exception:
            return pygame.font.Font(None, size + 4)

    font = make_font(18)
    big_font = make_font(24, bold=True)
    print("[_main] fonts ready, entering main loop", flush=True)

    # Moon orbital angle measured from +x axis (screen convention: x right,
    # y down). Start at 0 -> moon to the right of Earth.
    moon_angle = 0.0
    # Viewer position on Earth measured the same way (angle around earth
    # center). 0 = on the +x (night-side facing away from sun in this layout
    # since sun is on the -x side... actually with sun at left, +x faces away
    # from sun = midnight).  Start at -pi/2 (top of earth) = dawn/dusk-ish.
    viewer_angle = -math.pi / 2
    auto_moon = False
    auto_moon_speed = 0.6
    auto_earth = False
    auto_earth_speed = 0.6
    dragging_moon = False
    dragging_viewer = False
    month_sim = False
    sim_seconds = 0.0
    sim_speed = 1.0
    eclipses_enabled = False

    # Preallocate alpha surfaces reused every frame to avoid GC churn in WASM.
    shadow_surf = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
    # Sun ring glows: small surfaces sized to fit the largest pulsed radius.
    glow_max_r = SUN_RADIUS + 50
    glow_surf = pygame.Surface((glow_max_r * 2, glow_max_r * 2), pygame.SRCALPHA)

    running = True
    while running:
        dt = clock.tick(FPS) / 1000.0

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
                break
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    running = False
                    break
                elif event.key == pygame.K_SPACE:
                    auto_moon = not auto_moon
                elif event.key == pygame.K_e:
                    auto_earth = not auto_earth
                elif event.key == pygame.K_c:
                    eclipses_enabled = not eclipses_enabled
                elif event.key == pygame.K_m:
                    month_sim = not month_sim
                    if month_sim:
                        sim_seconds = 0.0
                        moon_angle = 0.0
                        viewer_angle = -math.pi / 2
                        auto_moon = False
                        auto_earth = False
                elif event.key == pygame.K_r:
                    moon_angle = 0.0
                    viewer_angle = -math.pi / 2
                    auto_moon = False
                    auto_earth = False
                    auto_moon_speed = 0.6
                    auto_earth_speed = 0.6
                    month_sim = False
                    sim_seconds = 0.0
                    sim_speed = 1.0
                elif event.key in (pygame.K_PLUS, pygame.K_EQUALS):
                    if month_sim:
                        sim_speed = min(sim_speed * 1.25, 8.0)
                    else:
                        auto_moon_speed = min(auto_moon_speed * 1.25, 8.0)
                        auto_earth_speed = min(auto_earth_speed * 1.25, 8.0)
                elif event.key == pygame.K_MINUS:
                    if month_sim:
                        sim_speed = max(sim_speed / 1.25, 0.1)
                    else:
                        auto_moon_speed = max(auto_moon_speed / 1.25, 0.05)
                        auto_earth_speed = max(auto_earth_speed / 1.25, 0.05)
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                mx, my = event.pos
                moon_x = EARTH_POS[0] + ORBIT_RADIUS * math.cos(moon_angle)
                moon_y = EARTH_POS[1] + ORBIT_RADIUS * math.sin(moon_angle)
                vx = EARTH_POS[0] + EARTH_RADIUS * math.cos(viewer_angle)
                vy = EARTH_POS[1] + EARTH_RADIUS * math.sin(viewer_angle)
                if (mx - moon_x) ** 2 + (my - moon_y) ** 2 <= (MOON_RADIUS + 8) ** 2:
                    dragging_moon = True
                elif (mx - vx) ** 2 + (my - vy) ** 2 <= 14 ** 2:
                    dragging_viewer = True
            elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
                dragging_moon = False
                dragging_viewer = False

        keys = pygame.key.get_pressed()
        if not month_sim:
            if keys[pygame.K_LEFT]:
                moon_angle -= 1.2 * dt
            if keys[pygame.K_RIGHT]:
                moon_angle += 1.2 * dt
            if keys[pygame.K_a]:
                viewer_angle -= 1.2 * dt
            if keys[pygame.K_d]:
                viewer_angle += 1.2 * dt
            if auto_moon:
                moon_angle += auto_moon_speed * dt
            if auto_earth:
                viewer_angle += auto_earth_speed * dt
        else:
            # 1 synodic month compressed into MONTH_REAL_SECONDS seconds.
            # Moon: 1 orbit per month.  Earth rotates SYNODIC_DAYS times.
            scaled_dt = dt * sim_speed
            sim_seconds += scaled_dt
            moon_rate   = (2 * math.pi) / MONTH_REAL_SECONDS
            viewer_rate = SYNODIC_DAYS * (2 * math.pi) / MONTH_REAL_SECONDS
            moon_angle   += moon_rate   * scaled_dt
            viewer_angle += viewer_rate * scaled_dt
            # Auto-stop after one full month.
            if sim_seconds >= MONTH_REAL_SECONDS:
                month_sim = False

        if dragging_moon:
            mx, my = pygame.mouse.get_pos()
            dx, dy = mx - EARTH_POS[0], my - EARTH_POS[1]
            if dx * dx + dy * dy > 1:
                moon_angle = math.atan2(dy, dx)
        if dragging_viewer:
            mx, my = pygame.mouse.get_pos()
            dx, dy = mx - EARTH_POS[0], my - EARTH_POS[1]
            if dx * dx + dy * dy > 1:
                viewer_angle = math.atan2(dy, dx)

        moon_angle %= 2 * math.pi
        viewer_angle %= 2 * math.pi

        # --- Compute positions ---
        moon_x = EARTH_POS[0] + ORBIT_RADIUS * math.cos(moon_angle)
        moon_y = EARTH_POS[1] + ORBIT_RADIUS * math.sin(moon_angle)

        viewer_x = EARTH_POS[0] + EARTH_RADIUS * math.cos(viewer_angle)
        viewer_y = EARTH_POS[1] + EARTH_RADIUS * math.sin(viewer_angle)
        viewer_zenith = (math.cos(viewer_angle), math.sin(viewer_angle))  # outward unit

        def angle_to_sun(px, py):
            return math.atan2(SUN_POS[1] - py, SUN_POS[0] - px)

        def unit_vec(from_x, from_y, to_x, to_y):
            dx, dy = to_x - from_x, to_y - from_y
            d = math.hypot(dx, dy)
            if d < 1e-9:
                return (0.0, 0.0), 0.0
            return (dx / d, dy / d), d

        earth_light_angle = angle_to_sun(*EARTH_POS)
        moon_light_angle  = angle_to_sun(moon_x, moon_y)

        earth_dir_from_moon = math.atan2(EARTH_POS[1] - moon_y, EARTH_POS[0] - moon_x)
        # Phase angle convention used by `k = (1 - cos φ)/2` and `phase_name`:
        #   φ = 0   -> New Moon  (Moon between Sun and Earth)
        #   φ = π   -> Full Moon (Moon opposite the Sun)
        # The bare angle (earth_dir_from_moon - moon_light_angle) measures the
        # Sun-Moon-Earth angle AT the Moon, which is the supplement of the
        # phase angle, so we add π.
        phase = (earth_dir_from_moon - moon_light_angle + math.pi) % (2 * math.pi)

        # --- Shadow cones ---
        earth_cone = umbra_cone(SUN_POS, SUN_RADIUS, EARTH_POS, EARTH_RADIUS)
        moon_cone  = umbra_cone(SUN_POS, SUN_RADIUS, (moon_x, moon_y), MOON_RADIUS)
        earth_pen  = penumbra_quad(SUN_POS, SUN_RADIUS, EARTH_POS, EARTH_RADIUS)
        moon_pen   = penumbra_quad(SUN_POS, SUN_RADIUS, (moon_x, moon_y), MOON_RADIUS)

        # --- Eclipse detection ---
        # Lunar eclipse: Moon center inside Earth's umbra region.
        lunar_eclipse = False
        lunar_partial = False
        if eclipses_enabled and earth_cone is not None:
            along, perp, urad = umbra_radius_at(earth_cone, (moon_x, moon_y))
            if urad > 0 and perp < urad - MOON_RADIUS * 0.4:
                lunar_eclipse = True
            elif urad > 0 and perp < urad + MOON_RADIUS:
                lunar_partial = True

        # Solar eclipse: does Moon's umbra hit Earth, and is the viewer in
        # the shadow path?  We test by casting a ray from each "sun edge"
        # through the corresponding moon edge and see if it sweeps over the
        # viewer point.  Cheaper proxy: angular sizes of Sun and Moon as
        # seen from the viewer.
        v_to_sun_vec, v_to_sun_d   = unit_vec(viewer_x, viewer_y, *SUN_POS)
        v_to_moon_vec, v_to_moon_d = unit_vec(viewer_x, viewer_y, moon_x, moon_y)
        sun_ang_r  = math.asin(min(1.0, SUN_RADIUS  / max(v_to_sun_d,  SUN_RADIUS  + 1)))
        moon_ang_r = math.asin(min(1.0, MOON_RADIUS / max(v_to_moon_d, MOON_RADIUS + 1)))
        # Angle between sun and moon as seen from viewer.
        cos_sm = v_to_sun_vec[0] * v_to_moon_vec[0] + v_to_sun_vec[1] * v_to_moon_vec[1]
        cos_sm = max(-1.0, min(1.0, cos_sm))
        sep = math.acos(cos_sm)
        # Is moon in front of sun from viewer's perspective?  In our 2D
        # layout the moon is in front of the sun whenever it is closer
        # along the viewer's line of sight; we just check sep against radii.
        solar_coverage = 0.0
        solar_eclipse_kind = None  # None | "partial" | "annular" | "total"
        sun_above_horizon = (
            viewer_zenith[0] * v_to_sun_vec[0]
            + viewer_zenith[1] * v_to_sun_vec[1]
        ) > 0
        if eclipses_enabled and sun_above_horizon and v_to_moon_d < v_to_sun_d:
            if sep < sun_ang_r + moon_ang_r:
                # Some overlap.
                if moon_ang_r >= sun_ang_r and sep <= moon_ang_r - sun_ang_r:
                    solar_eclipse_kind = "total"
                    solar_coverage = 1.0
                elif moon_ang_r < sun_ang_r and sep <= sun_ang_r - moon_ang_r:
                    solar_eclipse_kind = "annular"
                    solar_coverage = (moon_ang_r / sun_ang_r) ** 2
                else:
                    solar_eclipse_kind = "partial"
                    # Approximate fractional area overlap.
                    d = sep
                    R, r = sun_ang_r, moon_ang_r
                    try:
                        part1 = R * R * math.acos((d*d + R*R - r*r) / (2 * d * R))
                        part2 = r * r * math.acos((d*d + r*r - R*R) / (2 * d * r))
                        part3 = 0.5 * math.sqrt(
                            max(0.0, (-d + R + r) * (d + R - r) * (d - R + r) * (d + R + r))
                        )
                        overlap = part1 + part2 - part3
                        sun_area = math.pi * R * R
                        solar_coverage = max(0.0, min(1.0, overlap / sun_area))
                    except ValueError:
                        solar_coverage = 0.3

        # Viewer "moon above horizon" check.
        v_to_moon_dot = (
            viewer_zenith[0] * v_to_moon_vec[0]
            + viewer_zenith[1] * v_to_moon_vec[1]
        )
        moon_above_horizon = v_to_moon_dot > 0

        # --- Draw ---
        screen.fill(BG)

        # Sun glow (each ring pulses with a different period for a subtle "alive" feel).
        t_pulse = pygame.time.get_ticks() / 1000.0
        ring_specs = [
            # (alpha, base_radius_offset, pulse_period_s, pulse_phase, pulse_amp_px)
            (20, 40, 2.3, 0.0, 5),
            (35, 30, 3.1, 1.7, 4),
            (60, 20, 4.7, 2.9, 3),
        ]
        glow_cx = glow_max_r
        for alpha, base, period, ph, amp in ring_specs:
            r = SUN_RADIUS + base + amp * math.sin(2 * math.pi * t_pulse / period + ph)
            glow_surf.fill((0, 0, 0, 0))
            pygame.draw.circle(glow_surf, (*SUN_GLOW, alpha), (glow_cx, glow_cx), int(r))
            screen.blit(glow_surf, (SUN_POS[0] - glow_cx, SUN_POS[1] - glow_cx))
        pygame.draw.circle(screen, SUN_COLOR, SUN_POS, SUN_RADIUS)

        # Shadow cones (umbra + penumbra) drawn on the preallocated alpha surface.
        shadow_surf.fill((0, 0, 0, 0))
        if eclipses_enabled:
            if earth_pen:
                pygame.draw.polygon(shadow_surf, PENUMBRA, earth_pen)
            if moon_pen:
                pygame.draw.polygon(shadow_surf, PENUMBRA, moon_pen)
            if earth_cone:
                pygame.draw.polygon(shadow_surf, SHADOW_CLR, earth_cone["tri"])
            if moon_cone:
                pygame.draw.polygon(shadow_surf, SHADOW_CLR, moon_cone["tri"])
        screen.blit(shadow_surf, (0, 0))

        # Moon orbit.
        pygame.draw.circle(screen, ORBIT, EARTH_POS, ORBIT_RADIUS, width=1)

        # Earth (half-lit).
        draw_half_lit_body(screen, EARTH_POS, EARTH_RADIUS,
                           EARTH_LIT, EARTH_DARK, earth_light_angle)

        # Irregular polar ice cap centered on Earth. Because this is a top-down
        # view looking at the rotation axis, the cap stays at the center but
        # its irregular outline visibly rotates with the viewer.
        ice_verts = [
            (0.00, 15), (0.55, 19), (1.05, 12), (1.60, 17),
            (2.15, 13), (2.70, 18), (3.20, 14), (3.75, 11),
            (4.30, 16), (4.85, 13), (5.35, 18), (5.85, 14),
        ]
        cap_pts = [
            (EARTH_POS[0] + r * math.cos(viewer_angle + off),
             EARTH_POS[1] + r * math.sin(viewer_angle + off))
            for off, r in ice_verts
        ]
        pygame.draw.polygon(screen, (235, 240, 245), cap_pts)
        pygame.draw.polygon(screen, (170, 185, 210), cap_pts, width=1)

        pygame.draw.circle(screen, (40, 60, 100), EARTH_POS, EARTH_RADIUS, width=1)

        # Viewer's local meridian: a thin line through Earth's center from the
        # viewer to the antipode. Makes the rotation easy to track at a glance.
        anti_x = EARTH_POS[0] - EARTH_RADIUS * viewer_zenith[0]
        anti_y = EARTH_POS[1] - EARTH_RADIUS * viewer_zenith[1]
        pygame.draw.line(screen, (160, 100, 100),
                         (viewer_x, viewer_y), (anti_x, anti_y), 1)

        # Viewer marker on Earth's surface.
        vcolor = ECLIPSE_HI if solar_eclipse_kind else VIEWER_CLR
        # A small outward-pointing triangle.
        nx, ny = viewer_zenith
        tx, ty = -ny, nx  # tangent
        tip   = (viewer_x + nx * 10, viewer_y + ny * 10)
        baseL = (viewer_x + tx * 5,  viewer_y + ty * 5)
        baseR = (viewer_x - tx * 5,  viewer_y - ty * 5)
        pygame.draw.polygon(screen, vcolor, [tip, baseL, baseR])
        pygame.draw.circle(screen, (255, 255, 255),
                           (int(viewer_x), int(viewer_y)), 2)
        # Local zenith / horizon rays at viewer (faint).
        pygame.draw.line(screen, (90, 70, 70),
                         (viewer_x, viewer_y),
                         (viewer_x + nx * 50, viewer_y + ny * 50), 1)

        # Moon (half-lit). If eclipsed, tint red.
        if lunar_eclipse:
            draw_half_lit_body(screen, (moon_x, moon_y), MOON_RADIUS,
                               ECLIPSE_RED, MOON_DARK, moon_light_angle)
        else:
            draw_half_lit_body(screen, (moon_x, moon_y), MOON_RADIUS,
                               MOON_LIT, MOON_DARK, moon_light_angle)
        pygame.draw.circle(screen, (90, 90, 110),
                           (int(moon_x), int(moon_y)), MOON_RADIUS, width=1)

        # Labels.
        screen.blit(font.render("Sun",   True, TEXT),
                    (SUN_POS[0] - 18, SUN_POS[1] + SUN_RADIUS + 6))
        screen.blit(font.render("Earth", True, TEXT),
                    (EARTH_POS[0] - 24, EARTH_POS[1] + EARTH_RADIUS + 6))
        screen.blit(font.render("Moon",  True, TEXT),
                    (int(moon_x) - 22, int(moon_y) - MOON_RADIUS - 22))

        # Sky panel — view from the viewer's location.
        panel = pygame.Rect(WIDTH - 320, HEIGHT - 230, 300, 210)
        draw_sky_panel(
            screen, panel,
            viewer_zenith=viewer_zenith,
            sun_dir=v_to_sun_vec,
            sun_dist=v_to_sun_d,
            moon_dir=v_to_moon_vec,
            moon_dist=v_to_moon_d,
            phase=phase,
            lunar_eclipse=lunar_eclipse and moon_above_horizon,
            solar_eclipse=bool(solar_eclipse_kind),
            solar_coverage=solar_coverage,
        )

        # HUD info text.
        k = (1 - math.cos(phase)) / 2
        local_time = "Day" if sun_above_horizon else "Night"
        if not eclipses_enabled:
            ecl = "off (press C)"
            ecl_color = (140, 140, 160)
        elif solar_eclipse_kind:
            ecl = f"SOLAR ECLIPSE ({solar_eclipse_kind}, {solar_coverage*100:.0f}%)"
            ecl_color = ECLIPSE_HI
        elif lunar_eclipse:
            ecl = "LUNAR ECLIPSE (total)"
            ecl_color = ECLIPSE_HI
        elif lunar_partial:
            ecl = "Lunar eclipse (partial)"
            ecl_color = (255, 180, 120)
        else:
            ecl = "none"
            ecl_color = (140, 140, 160)

        # Two-column rows: (label, value, font, color) — value drawn at a fixed x offset
        # so columns align even with proportional fonts. A row whose label is None is
        # rendered as a single-column line (used for help text). An empty tuple is a gap.
        info_rows = [
            ("Moon orbit angle:", f"{math.degrees(moon_angle):6.1f} deg", font, TEXT),
            ("Phase angle:",      f"{math.degrees(phase):6.1f} deg",      font, TEXT),
            ("Illuminated:",      f"{k * 100:5.1f}%",                     font, TEXT),
            ("Phase:",            phase_name(phase),                      big_font, (255, 230, 140)),
            None,
            ("Viewer angle:",     f"{math.degrees(viewer_angle):6.1f} deg", font, TEXT),
            ("Local:",            f"{local_time}, moon "
                                  f"{'up' if moon_above_horizon else 'down'}", font, TEXT),
            ("Eclipse:",          ecl,                                     font, ecl_color),
            None,
        ]
        if month_sim:
            sim_day = sim_seconds / MONTH_REAL_SECONDS * SYNODIC_DAYS
            info_rows.append(
                ("Month sim:",
                 f"Day {sim_day:5.2f} / {SYNODIC_DAYS:.2f}  (x{sim_speed:.2f})",
                 font, (160, 230, 160))
            )
        help_lines = [
            ("Left/Right: rotate moon       drag moon",             font, TEXT),
            ("A / D: move viewer            drag viewer",           font, TEXT),
            ("Space: auto-orbit moon        E: auto-spin earth",    font, TEXT),
            ("C: toggle eclipses           M: month sim",           font, TEXT),
            ("+/- speed     R: reset",                              font, TEXT),
        ]

        x_label = 14
        x_value = 170     # aligned column for all values
        y = 14
        for row in info_rows:
            if row is None:
                y += font.get_height() // 2 + 2
                continue
            label, value, f, color = row
            screen.blit(f.render(label, True, color), (x_label, y))
            screen.blit(f.render(value, True, color), (x_value, y))
            y += f.get_height() + 2
        for line, f, color in help_lines:
            screen.blit(f.render(line, True, color), (x_label, y))
            y += f.get_height() + 2

        # Caption above panel.
        cap = font.render("Sky from viewer", True, TEXT)
        screen.blit(cap, (panel.centerx - cap.get_width() // 2, panel.top - 22))

        pygame.display.flip()
        # Yield to the browser/event loop (required for pygbag / WebAssembly).
        await asyncio.sleep(0)

    pygame.quit()


if __name__ == "__main__":
    main()
