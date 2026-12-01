#version 300 es
precision highp float;

in vec3 v_normal;

uniform vec4 u_diffuseColor;

out vec4 outColor;

void main() {
    // Simple shading so the faces of each cube can be told apart
    float light = 0.55 + 0.45 * max(dot(normalize(v_normal), normalize(vec3(0.3, 1.0, 0.5))), 0.0);
    outColor = vec4(u_diffuseColor.rgb * light, u_diffuseColor.a);
}
