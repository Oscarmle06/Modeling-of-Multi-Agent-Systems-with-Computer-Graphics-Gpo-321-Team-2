#version 300 es
precision highp float;

in vec3 v_normal;
in vec2 v_texcoord;

uniform vec4 u_diffuseColor;
uniform sampler2D u_texture;
uniform vec4 u_overlay;

out vec4 outColor;

void main() {
    vec4 color = texture(u_texture, v_texcoord) * u_diffuseColor;
    if (color.a < 0.5) {
        discard;
    }
    // Paint the whole model with the overlay color, keeping its light and dark areas
    float brightness = dot(color.rgb, vec3(0.3, 0.59, 0.11));
    color.rgb = mix(color.rgb, u_overlay.rgb * (0.4 + brightness), u_overlay.a);
    float light = 0.55 + 0.45 * max(dot(normalize(v_normal), normalize(vec3(0.3, 1.0, 0.5))), 0.0);
    outColor = vec4(color.rgb * light, 1.0);
}
