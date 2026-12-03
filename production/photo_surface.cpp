// Rasterize the nearest photographed surface. Each vertex contains screen X/Y,
// camera depth, source U/V in pixels and the inverse camera distance.
#include <algorithm>
#include <cmath>
#include <cstdint>

extern "C" void texture_map(int width, int height, const float *vertices, const int32_t *indices,
                            int triangle_count, float *depth, float *uv) {
    for (int i = 0; i < triangle_count; ++i) {
        const float *a = vertices + 6 * indices[3 * i];
        const float *b = vertices + 6 * indices[3 * i + 1];
        const float *c = vertices + 6 * indices[3 * i + 2];
        const float determinant =
            (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1]);
        if (std::abs(determinant) < 0.00001f) continue;

        const int x0 = std::max(0, int(std::ceil(std::min({a[0], b[0], c[0]}))));
        const int x1 = std::min(width - 1, int(std::floor(std::max({a[0], b[0], c[0]}))));
        const int y0 = std::max(0, int(std::ceil(std::min({a[1], b[1], c[1]}))));
        const int y1 = std::min(height - 1, int(std::floor(std::max({a[1], b[1], c[1]}))));
        for (int y = y0; y <= y1; ++y) {
            for (int x = x0; x <= x1; ++x) {
                const float u = ((b[1] - c[1]) * (x - c[0]) + (c[0] - b[0]) * (y - c[1]))
                                / determinant;
                const float v = ((c[1] - a[1]) * (x - c[0]) + (a[0] - c[0]) * (y - c[1]))
                                / determinant;
                const float q = 1 - u - v;
                if (u < -.0002f || v < -.0002f || q < -.0002f) continue;

                const int pixel = y * width + x;
                const float z = u * a[2] + v * b[2] + q * c[2];
                if (z <= depth[pixel]) continue;
                depth[pixel] = z;
                const float inverse_distance = u * a[5] + v * b[5] + q * c[5];
                uv[2 * pixel] =
                    (u * a[3] * a[5] + v * b[3] * b[5] + q * c[3] * c[5]) / inverse_distance;
                uv[2 * pixel + 1] =
                    (u * a[4] * a[5] + v * b[4] * b[5] + q * c[4] * c[5]) / inverse_distance;
            }
        }
    }
}
