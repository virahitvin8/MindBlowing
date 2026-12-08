//!HOOK MAIN
//!BIND HOOKED
//!DESC MindBlowing 6-Fold Psychedelic Kaleidoscope

vec4 hook() {
    vec2 uv = HOOKED_pos - 0.5;
    float t = float(frame) * 0.025;

    float r = length(uv);
    float a = atan(uv.y, uv.x) + t * 0.35;

    // 6-fold radial kaleidoscope symmetry
    float seg = 3.14159265 / 3.0;
    a = mod(a, seg);
    a = abs(a - seg * 0.5);

    vec2 kuv = vec2(cos(a), sin(a)) * r + 0.5;
    kuv = clamp(kuv, 0.0, 1.0);

    // Subtle prism split
    float cr = HOOKED_tex(clamp(kuv + vec2(0.005 * sin(t), 0.0), 0.0, 1.0)).r;
    float cg = HOOKED_tex(kuv).g;
    float cb = HOOKED_tex(clamp(kuv - vec2(0.005 * cos(t), 0.0), 0.0, 1.0)).b;

    vec3 col = vec3(cr, cg, cb);
    vec3 prism = 0.5 + 0.5 * cos(t * 1.4 + r * 6.0 + vec3(0.0, 2.1, 4.2));
    col = mix(col, col * (0.7 + 0.6 * prism), 0.4);

    return vec4(col, 1.0);
}
