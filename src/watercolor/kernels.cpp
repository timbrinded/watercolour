// Cell and face operations for flow, optics and rendering. Each call reads
// neighbours from a completed pass. Only the owning cell writes a result.
// Preserve Torch's float32 operation order. Contractions are disabled except
// for explicit fmaf in the convolutions.
#ifdef __CUDACC__
#define KERNEL extern "C" __global__
#define LOCAL __device__ inline
#define EACH_CELL if (int i = blockIdx.x * blockDim.x + threadIdx.x; i < count)
#else
#include <cmath>
#define KERNEL extern "C"
#define LOCAL inline
#define EACH_CELL _Pragma("omp parallel for schedule(static) if (count >= 16384)") for (int i = 0; i < count; ++i)
#endif

LOCAL float lower(float a, float b) {
    return a < b ? a : b;
}
LOCAL float upper(float a, float b) {
    return a > b ? a : b;
}
LOCAL float clamp(float a, float low, float high) {
    return a < low ? low : a > high ? high : a;
}

// Each cell owns the faces below it and to its right. Exterior faces are
// zeroed on allocation and never visited. The CPU traverses one row at a
// time so the compiler can vectorize the interior. At the first and last
// faces a zero offset makes the corresponding concentration slope zero.
struct Face {
    int index;       // vertical faces first, then horizontal faces
    int first;       // first of the two adjacent cells, across all planes
    int cell;        // that cell within its plane
    int step;        // distance to the second cell
    int back, ahead; // offsets for the two additional slope samples
    int plane;       // sheet for water flux, pigment for paint flux
    bool vertical;
};

template <class F> LOCAL void faces(int count, int height, int width, int cells, F operation) {
    int planes = count / 2;
#ifdef __CUDACC__
    EACH_CELL {
        bool vertical = i < planes;
        int lo = vertical ? i : i - planes;
        int a = lo % cells;
        int pos = vertical ? a / width % height : a % width;
        int length = vertical ? height : width;
        int step = vertical ? width : 1;
        if (pos + 1 < length)
            operation(Face{i, lo, a, step, pos > 0 ? step : 0, pos + 2 < length ? step : 0, lo / cells, vertical});
    }
#else
#pragma omp parallel for schedule(static) if (count >= 16384)
    for (int row = 0; row < count; row += width) {
        bool vertical = row < planes;
        int lo = vertical ? row : row - planes;
        int a = lo % cells, pos = a / width % height;
        if (vertical && pos + 1 == height) continue;
        if (vertical) {
            int back = pos > 0 ? width : 0, forward = pos + 2 < height ? width : 0;
#pragma omp simd
            for (int x = 0; x < width; ++x)
                operation(Face{row + x, lo + x, a + x, width, back, forward, lo / cells, true});
        } else if (width > 1) {
            operation(Face{row, lo, a, 1, 0, width > 2, lo / cells, false});
#pragma omp simd
            for (int x = 1; x < width - 2; ++x)
                operation(Face{row + x, lo + x, a + x, 1, 1, 1, lo / cells, false});
            int last = width - 2;
            if (last > 0) operation(Face{row + last, lo + last, a + last, 1, 1, 0, lo / cells, false});
        }
    }
#endif
}

KERNEL void pressure(int count, int height, int width, const float *water, const float *smooth, const bool *wet,
                     float *curvature, float *pool, float tension) {
    EACH_CELL {
        int row = i / width % height, col = i % width;
        float depth = water[i], mean = smooth[i];
        float curve = 0.f, broad = 0.f;
        int neighbours[] = {i - width, i + width, i - 1, i + 1};
        bool inside[] = {row > 0, row + 1 < height, col > 0, col + 1 < width};
        for (int side = 0; side < 4; ++side) {
            int j = neighbours[side];
            if (inside[side] && wet[j]) {
                curve += water[j] - depth;
                broad += smooth[j] - mean;
            }
        }
        curvature[i] = curve;
        pool[i] = mean - tension * broad;
    }
}

KERNEL void water_flux(int count, int height, int width, const float *water, const float *fine, const float *curvature,
                       const float *pool, const float *body, const float *thickness, const bool *wet,
                       const float *advance, const float *wicking, const bool *sealed, const float *tilt, float *base,
                       float *stream, float rate, float surface_rate, float viscosity, float limit, float cap,
                       float tension, float damping, float speed, float release, float minimum, float stream_divisor,
                       float stable) {
    faces(count, height, width, height * width, [=](Face face) {
        int a = face.first, b = a + face.step;
        float lo = water[a], hi = water[b];
        float depth = lower(0.5f * (lo + hi), limit);
        float u = thickness[a], v = thickness[b];
        float slowed = (1.f / (1.f + viscosity * 0.5f * (u + v))) * rate;
        float mobility = slowed * lower(depth * depth * depth, cap);
        float wick = slowed * lower(wicking[a], wicking[b]);
        float pull = tilt[2 * face.plane + int(!face.vertical)];
        float flux = (mobility + wick) * (fine[a] - fine[b] + pull);
        flux += mobility * tension * (curvature[b] - curvature[a]) / (1.f + damping * mobility * tension);
        flux += speed * mobility * (pool[a] - pool[b]) * lower(body[a], body[b]);
        float downhill = release * pull;
        float open = 1.f - float(sealed[a] | sealed[b]);
        float high = upper(float(wet[b]), float(lo > advance[b] * clamp(1.f - downhill, 0.1f, 2.f)));
        float low = upper(float(wet[a]), float(hi > advance[a] * clamp(1.f + downhill, 0.1f, 2.f)));
        base[face.index] = flux * (flux > 0.f ? high : low) * open;
#ifdef __CUDACC__
        float free = clamp((depth - minimum) * stream_divisor, 0.f, 1.f);
#else
        float free = clamp((depth - minimum) / stream_divisor, 0.f, 1.f);
#endif
        float spreading = surface_rate * depth * upper(u, v);
        float held = (1.f / upper(spreading, stable)) * stable;
        stream[face.index] = surface_rate * held * free * (depth * depth) * (u - v) * (wet[a] & wet[b]) * open;
    });
}

// Accumulate outgoing flux in the same order as _outflow. At the start of
// a row or sheet the preceding plane ends with a zero boundary face.
KERNEL void outflow_share(int count, int width, const float *flux, const float *available, float *share,
                          float fraction) {
    EACH_CELL {
        float out = upper(flux[i], 0.f);
        if (i >= width) out += upper(-flux[i - width], 0.f);
        out += upper(flux[count + i], 0.f);
        if (i > 0) out += upper(-flux[count + i - 1], 0.f);
        share[i] = lower(available[i] * fraction / (out + 1.e-9f), 1.f);
    }
}

KERNEL void limit_flux(int count, int width, float *__restrict flux, const float *__restrict share) {
#ifdef __CUDACC__
    EACH_CELL {
        if (i + width < count) flux[i] *= flux[i] > 0.f ? share[i] : share[i + width];
        if (i + 1 < count) flux[i + count] *= flux[i + count] > 0.f ? share[i] : share[i + 1];
    }
#else
#pragma omp parallel for simd if (count >= 16384)
    for (int i = 0; i < count - width; ++i) {
        float left = share[i], right = share[i + width];
        flux[i] *= flux[i] > 0.f ? left : right;
    }
#pragma omp parallel for simd if (count >= 16384)
    for (int i = 0; i < count - 1; ++i)
        flux[i + count] *= flux[i + count] > 0.f ? share[i] : share[i + 1];
#endif
}

KERNEL void accelerate(int count, int height, int width, const float *water, const float *thickness, const bool *sealed,
                       float *momentum, const float *head, float *wave, float dt, float max_speed_sq, float shine,
                       float limit, float bottom_drag, float viscosity, float wave_speed_sq) {
    int cells = count / 2;
    EACH_CELL {
        bool vertical = i < cells;
        int a = vertical ? i : i - cells;
        int step = vertical ? width : 1;
        int position = vertical ? (a / width) % height : a % width;
        int end = vertical ? height : width;
        float depth = water[a];
        float free = clamp(depth - shine, 0.f, limit) * !sealed[a];
        float drag = bottom_drag * (1.f + viscosity * thickness[a]) * dt;
        float damp = free * free / upper(free * free + drag, 1.e-9f);
        float speed = lower(free * wave_speed_sq, max_speed_sq);
        float motion = momentum[i] * damp;
        wave[i] = 0.f;
        for (int side = 0; side < 2; ++side) {
            if (side == 0 ? position + 1 < end : position > 0) {
                int b = side == 0 ? a + step : a - step;
                float other = clamp(water[b] - shine, 0.f, limit) * !sealed[b];
                float common = lower(speed, lower(other * wave_speed_sq, max_speed_sq));
                float slope = side == 0 ? head[a] - head[b] : head[b] - head[a];
                motion += 0.5f * dt * common * slope;
                if (side == 0) wave[i] = common;
            }
        }
        momentum[i] = motion;
    }
}

KERNEL void current(int count, int height, int width, const float *momentum, const float *head, const float *wave,
                    const float *base, float *total, float dt) {
    int cells = count / 2;
    faces(count, height, width, cells, [=](Face face) {
        int i = face.index, a = face.first, step = face.step;
        float speed = wave[i];
        float slope = head[a] - head[a + step];
        float surge = 0.5f * dt * (momentum[i] + momentum[i + step] + sqrtf(speed) * slope) * (speed > 0.f);
        total[i] = base[i] + surge;
    });
}

KERNEL void transport_motion(int count, int height, int width, float *momentum, const float *velocity, float *head,
                             const float *total, const float *base, float damping) {
    EACH_CELL {
        float v = momentum[i], h = momentum[count + i], displacement = head[i];
        int row = i / width % height, col = i % width;
        int faces[] = {i, i - width, count + i, count + i - 1};
        int neighbours[] = {i + width, i - width, i + 1, i - 1};
        bool inside[] = {row + 1 < height, row > 0, col + 1 < width, col > 0};
        for (int side = 0; side < 4; ++side) {
            if (!inside[side]) continue;
            int face = faces[side];
            float flux = total[face], extra = flux - base[face];
            bool forward = (side % 2 == 0);
            int source = (flux > 0.f) == forward ? i : neighbours[side];
            float amount = forward ? -flux : flux;
            v += velocity[source] * amount;
            h += velocity[source + count] * amount;
            displacement += forward ? -extra : extra;
        }
        momentum[i] = v;
        momentum[i + count] = h;
        head[i] = displacement * damping;
    }
}

// Half a van Leer slope for the concentration carried by a current.
LOCAL float slope(float left, float right) {
    float sign = float(left > 0.f) - float(left < 0.f);
    return upper(left * right, 0.f) / upper(fabsf(left) + fabsf(right), 1.e-9f) * sign;
}

// A settled grain rolls under the same conditions as a suspended one.
LOCAL float sediment(float depth, float downhill, float a, float b, float onset, float roll) {
    float freedom = clamp((depth - onset) * roll, 0.f, 1.f);
    return downhill * (downhill > 0.f ? a : b) * freedom * freedom;
}

// Specialize outside the face loop. Branching per face prevents the CPU
// compiler from vectorizing the slope calculation in moving water.
template <bool Moving> struct Current {
    static constexpr bool enabled = Moving;
};

KERNEL void pigment_flux(int count, int height, int width, int cells, const float *water, const bool *wet,
                         const float *tooth, const float *drift, const float *concentration, const float *suspended,
                         const float *base, const float *stream, const float *total, float *pigment, float spread,
                         float onset, float roll) {
    auto compute = [=](auto current) {
        faces(count, height, width, cells, [=](Face f) {
            int a = f.cell, b = a + f.step;
            int lo = f.first, hi = lo + f.step;
            int face = f.vertical ? a : cells + a;
            float flow = base[face] + stream[face];
            float u = concentration[lo], v = concentration[hi];
            float depth = lower(water[a], water[b]) * (wet[a] & wet[b]);
            float thin = lower(depth, 1.f);
            float paint = (flow > 0.f ? u : v) * flow + spread * thin * thin * (u - v);
            if constexpr (decltype(current)::enabled) {
                float carried = total[face] - base[face];
                float mid = (v - u) * (wet[a] & wet[b]);
                float left = (u - concentration[lo - f.back]) * (wet[a - f.back] & wet[a]);
                float right = (concentration[hi + f.ahead] - v) * (wet[b] & wet[b + f.ahead]);
                float correction = slope(carried > 0.f ? left : mid, carried > 0.f ? mid : right);
                paint += (carried > 0.f ? u + correction : v - correction) * carried;
            }
            float downhill = drift[f.plane] * (tooth[a] - tooth[b]);
            pigment[f.index] = paint + sediment(depth, downhill, suspended[lo], suspended[hi], onset, roll);
        });
    };
    if (total)
        compute(Current<true>{});
    else
        compute(Current<false>{});
}

LOCAL float transfer(int count, int width, int i, const float *field, const float *flux) {
    float value = field[i] - flux[i];
    if (i >= width) value += flux[i - width];
    value -= flux[i + count];
    if (i > 0) value += flux[i + count - 1];
    return value;
}

KERNEL void transport(int count, int width, float *field, const float *flux) {
    EACH_CELL {
        float value = transfer(count, width, i, field, flux);
        field[i] = value < 0.f ? 0.f : value;
    }
}

KERNEL void roll_grains(int count, int height, int width, int cells, const float *water, const bool *wet,
                        const float *tooth, const float *rolling, const float *loose, float *flux, float onset,
                        float roll) {
    faces(count, height, width, cells, [=](Face face) {
        int a = face.cell, b = a + face.step, lo = face.first;
        float depth = lower(water[a], water[b]) * (wet[a] & wet[b]);
        float downhill = rolling[face.plane] * (tooth[a] - tooth[b]);
        flux[face.index] = sediment(depth, downhill, loose[lo], loose[lo + face.step], onset, roll);
    });
}

KERNEL void settle(int count, int width, int cells, const float *flux, const bool *wet, const float *tooth,
                   const float *unfixed, const float *density, const float *staining, const float *granulation,
                   float *suspended, float *deposited, float *buried, float dt, float resolubility) {
    EACH_CELL {
        int a = i % cells, colour = i / cells;
        float top = transfer(count, width, i, deposited, flux);
        float loose = top * unfixed[a];
        float lifting =
            (1.f + (tooth[a] - 1.f) * granulation[colour]) * (density[colour] / staining[colour]) * resolubility;
        float down = suspended[i] * (1.f - tooth[a] * granulation[colour]) * density[colour] * dt;
        float up = loose * lifting;
        float exchange = upper(lower((down - up) * wet[a], suspended[i]), -loose);
        float risen = lower(buried[i] * unfixed[a] * lifting * wet[a], buried[i]);
        suspended[i] = suspended[i] - exchange + risen;
        deposited[i] = top + exchange;
        buried[i] -= risen;
    }
}

#ifndef __CUDACC__
// One-dimensional Gaussian pass. As in conv2d, accumulate left to right
// with one fused multiply-add per sample. The caller supplies a zeroed output.
KERNEL void smooth(int count, int height, int width, int reach, int vertical, const float *__restrict input,
                   float *__restrict output, const float *weights) {
#pragma omp parallel for schedule(static) if (count >= 16384)
    for (int i = 0; i < count; i += width) {
        int row = i / width % height;
        for (int k = -reach; k <= reach; ++k) {
            if (vertical && (row + k < 0 || row + k >= height)) continue;
            int start = !vertical && k < 0 ? -k : 0;
            int end = !vertical && k > 0 ? width - k : width;
            int offset = vertical ? k * width : k;
            for (int j = start; j < end; ++j)
                output[i + j] = fmaf(input[i + j + offset], weights[k + reach], output[i + j]);
        }
    }
}
#endif

// Replicate the outer cells. Across an edge left crisp by a pen or a mask,
// transfer no paint. A smooth layer uses the same tap order as conv2d.
KERNEL void blend(int count, int height, int width, int vertical, const float *input, const float *suspended,
                  float *output, const bool *crisp, float before, float centre, float after, float strength) {
    auto tint = [=](int i) { return strength * (suspended ? input[i] + suspended[i] : input[i]); };
    auto mix = [=](int i, int cell, int left, int right) {
        float a = tint(i - left), b = tint(i), c = tint(i + right);
        if (crisp) {
            bool here = crisp[cell];
            float out = before * (b - c) * (here == crisp[cell + right]);
            float in = before * (a - b) * (here == crisp[cell - left]);
            output[i] = b - out + in;
        } else {
            output[i] = fmaf(c, after, fmaf(b, centre, a * before));
        }
    };
    int cells = height * width;
#ifdef __CUDACC__
    EACH_CELL {
        int step = vertical ? width : 1;
        int position = vertical ? i / width % height : i % width;
        int end = vertical ? height : width;
        mix(i, i % cells, position > 0 ? step : 0, position + 1 < end ? step : 0);
    }
#else
#pragma omp parallel for schedule(static) if (count >= 16384)
    for (int i = 0; i < count; i += width) {
        int cell = i % cells;
        int first = 0, end = width;
        int left = cell > 0 ? width : 0, right = cell + width < cells ? width : 0;
        if (!vertical) {
            mix(i, cell, 0, width > 1);
            if (width > 1) mix(i + width - 1, cell + width - 1, 1, 0);
            first = left = right = 1;
            end = width - 1;
        }
#pragma omp simd
        for (int x = first; x < end; ++x)
            mix(i + x, cell + x, left, right);
    }
#endif
}

// Kubelka-Munk coefficients of one channel of a layer of paint.
struct Layer {
    float a, b, thickness;
};

LOCAL Layer coefficients(float absorption, float scattering) {
    float k = absorption + 1.e-6f, s = scattering + 1.e-4f;
    float a = 1.f + k / s, b = sqrtf(a * a - 1.f);
    return {a, b, lower(b * s, 20.f)};
}

#ifdef __CUDACC__
KERNEL void layer_of(int count, const float *absorption, const float *scattering, float *reflectance,
                     float *transmittance) {
    EACH_CELL {
        Layer layer = coefficients(absorption[i], scattering[i]);
        float sh = sinhf(layer.thickness), ch = coshf(layer.thickness);
        float denominator = layer.a * sh + layer.b * ch;
        reflectance[i] = sh / denominator;
        transmittance[i] = layer.b / denominator;
    }
}
#else
// On CPU keep Torch's vector sinh and cosh, which round differently from
// the scalar functions. Reuse the coefficient buffers for the result.
KERNEL void optical_depth(int count, const float *absorption, const float *scattering, float *a, float *b,
                          float *thickness) {
    EACH_CELL {
        Layer layer = coefficients(absorption[i], scattering[i]);
        a[i] = layer.a;
        b[i] = layer.b;
        thickness[i] = layer.thickness;
    }
}

KERNEL void layer_of(int count, float *a, float *b, const float *sh, const float *ch) {
    EACH_CELL {
        float denominator = a[i] * sh[i] + b[i] * ch[i];
        a[i] = sh[i] / denominator;
        b[i] = b[i] / denominator;
    }
}
#endif

KERNEL void lay_over(int count, const float *reflectance, const float *transmittance, const float *background,
                     float *colour) {
    EACH_CELL {
        float r = reflectance[i], t = transmittance[i], below = lower(background[i], 1.f);
        colour[i] = r + t * t * below / (1.f - r * below);
    }
}

// Centred differences inside the sheet and one-sided differences at its edge.
struct Gradient {
    int up, down, left, right;
    float dy, dx;

    LOCAL Gradient(int i, int height, int width) {
        int row = i / width, col = i % width;
        up = row > 0 ? i - width : i;
        down = row + 1 < height ? i + width : i;
        left = col > 0 ? i - 1 : i;
        right = col + 1 < width ? i + 1 : i;
        dy = up == i || down == i ? 1.f : 0.5f;
        dx = left == i || right == i ? 1.f : 0.5f;
    }
    LOCAL float vertical(const float *field) const { return (field[down] - field[up]) * dy; }
    LOCAL float horizontal(const float *field) const { return (field[right] - field[left]) * dx; }
};

KERNEL void refract(int count, int height, int width, const float *depth, const float *surface, const float *grain,
                    const float *following, float *down, float *across, float *departure, float slant, float bending,
                    float mirroring) {
    EACH_CELL {
        Gradient gradient(i, height, width);
        float y = gradient.vertical(surface), x = gradient.horizontal(surface);
        down[i] = depth[i] * (slant + bending * y);
        across[i] = depth[i] * (slant + bending * x);
        x = x + following[i] * gradient.horizontal(grain) - mirroring;
        y = y + following[i] * gradient.vertical(grain) - mirroring;
        departure[i] = x * x + y * y;
    }
}

KERNEL void illuminate(int count, int height, int width, const float *down, const float *across, const float *sheen,
                       const float *water, const float *saturation, const float *capacity, float *colour, float least,
                       float paper_darkening, float film_darkening) {
    EACH_CELL {
        Gradient gradient(i, height, width);
        float spread = (1.f + gradient.vertical(down)) * (1.f + gradient.horizontal(across)) -
                       gradient.horizontal(down) * gradient.vertical(across);
        float lamp = upper(1.f / upper(spread, least), least);
        float damp = clamp(saturation[i] / capacity[i], 0.f, 1.f);
        float shade = 1.f - paper_darkening * damp - film_darkening * clamp(water[i], 0.f, 1.f);
        for (int k = 0; k < 3; ++k) {
            int index = k * count + i;
            float paint = clamp(colour[index] * shade, 0.f, 1.f);
            colour[index] = clamp(paint * lamp + sheen[i], 0.f, 1.f);
        }
    }
}
