//!HOOK MAIN
//!BIND HOOKED
//!DESC MindBlowing Psychedelic Chromatic Wave & Hue Shift

vec4 hook() {
    vec2 uv = HOOKED_pos;
    float t = float(frame) * 0.03;

    // Subtle psychedelic wave distortion
    vec2 offset = vec2(
        sin(uv.y * 12.0 + t * 1.7) * 0.004,
        cos(uv.x * 10.0 + t * 1.3) * 0.004
    );

    // Chromatic aberration split
    float r = HOOKED_tex(uv + offset + vec2(0.004 * sin(t), 0.0)).r;
    float g = HOOKED_tex(uv + offset).g;
    float b = HOOKED_tex(uv + offset - vec2(0.004 * cos(t), 0.0)).b;

    vec3 col = vec3(r, g, b);

    // Smooth rainbow tint modulation
    vec3 tint = 0.5 + 0.5 * cos(t + uv.xyx * 3.0 + vec3(0.0, 2.0, 4.0));
    col = mix(col, col * (0.75 + 0.5 * tint), 0.45);

    return vec4(col, 1.0);
}
