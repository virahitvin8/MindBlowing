//!HOOK MAIN
//!BIND HOOKED
//!DESC MindBlowing Real-Time Red/Cyan 3D Anaglyph

vec4 hook() {
    vec2 uv = HOOKED_pos;
    float sep = 0.0055;

    // Left eye (Red) & Right eye (Cyan) horizontal disparity
    vec3 left_px  = HOOKED_tex(vec2(clamp(uv.x - sep, 0.0, 1.0), uv.y)).rgb;
    vec3 right_px = HOOKED_tex(vec2(clamp(uv.x + sep, 0.0, 1.0), uv.y)).rgb;

    // Luminance-preserving Dubois-style anaglyph blend
    float r = 0.299 * left_px.r + 0.587 * left_px.g + 0.114 * left_px.b;
    float g = right_px.g;
    float b = right_px.b;

    return vec4(r, g, b, 1.0);
}
