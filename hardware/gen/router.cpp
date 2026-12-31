// A small grid router for this board: PathFinder negotiated congestion over A* search.
//
// Every net is routed on a fine grid with its true clearances. In the first rounds nets may
// overlap; each round makes shared spots more expensive, so nets with an alternative move away and
// the last net standing keeps the spot (McMurchie and Ebeling, 1995). A final pass reroutes each net
// against fixed neighbours to shorten it. Supply pins may finish at a via into their inner plane.
//
// Input and output are plain text written and read by route_board.py. Units: mm.
// Build: g++ -O3 -std=c++17 -o router router.cpp
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <iostream>
#include <map>
#include <queue>
#include <set>
#include <sstream>
#include <string>
#include <vector>
using namespace std;

static const int L = 4;                                   // F.Cu, In1.Cu, In2.Cu, B.Cu
static const int DX[8] = {1, 1, 0, -1, -1, -1, 0, 1};     // eight directions, 45 degrees apart
static const int DY[8] = {0, 1, 1, 1, 0, -1, -1, -1};
static const float DLEN[8] = {1, 1.41421356f, 1, 1.41421356f, 1, 1.41421356f, 1, 1.41421356f};

struct Type { double w, clr; };                           // track width and clearance
struct Shape { char kind; int net, mask; vector<double> v; int flag; };   // R, C, S, P
struct Seg { int layer; double w; int a, b; };
struct Step { int cell; int8_t layer, type; };            // type -1 marks a via
struct Net {
    string name;
    vector<int> types;           // preferred first
    int plane = -1;              // inner layer that carries this net
    double weight = 1;           // order: larger first
    int via = 0;                 // index of its via type
    vector<vector<Step>> paths;
    vector<int> vias;
    bool fast = false;           // must stay over one plane: may not cross a fence
    bool failed = false;
    pair<int, int> stuck;        // where a connection could not be made
};

double pitch, half_board, via_d, via_drill, via_clr, via_clr2;
int N;                                                    // grid points per side
vector<Type> types;                                       // the last two entries are vias
vector<Net> nets;                                         // index 0 unused
vector<Shape> shapes;
vector<double> layer_cost = {1, 1e9, 1, 1};
double via_cost = 14;
int VT;                                                   // index of the first via type

vector<int16_t> own;                                      // [type][layer][cell]: 0 free, n net, -1 blocked
vector<uint16_t> occ;                                     // [type][layer][cell]: nets whose halo is here
vector<float> hist_;                                      // [layer][cell]
vector<int16_t> copper;                                   // [layer][cell]: net of fixed copper
vector<int> comp;                                         // [layer][cell]: connected piece of that copper
vector<uint8_t> no_via;                                   // too close to a pad or another hole
vector<uint8_t> fence;                                    // [layer][cell]: gap in the plane next to it
vector<int16_t> plane_net;                                // [layer][cell]: net of the inner plane

inline size_t at(int l, int c) { return (size_t)l * N * N + c; }
inline size_t at(int t, int l, int c) { return ((size_t)t * L + l) * N * N + c; }
inline int cell(int x, int y) { return y * N + x; }
inline double px(int c) { return (c % N) * pitch - half_board; }
inline double py(int c) { return (c / N) * pitch - half_board; }

double pt_seg(double x, double y, double ax, double ay, double bx, double by) {
    double vx = bx - ax, vy = by - ay, q = vx * vx + vy * vy;
    double t = q == 0 ? 0 : max(0.0, min(1.0, ((x - ax) * vx + (y - ay) * vy) / q));
    return hypot(x - ax - t * vx, y - ay - t * vy);
}
// distance from a point to a shape, 0 inside
double dist(const Shape& s, double x, double y) {
    const auto& v = s.v;
    if (s.kind == 'R') return hypot(max({v[0] - x, 0.0, x - v[2]}), max({v[1] - y, 0.0, y - v[3]}));
    if (s.kind == 'C') return max(0.0, hypot(x - v[0], y - v[1]) - v[2]);
    if (s.kind == 'S') return max(0.0, pt_seg(x, y, v[0], v[1], v[2], v[3]) - v[4] / 2);
    bool in = false;
    double d = 1e9;
    size_t n = v.size() / 2;
    for (size_t i = 0, j = n - 1; i < n; j = i++) {
        double xi = v[2 * i], yi = v[2 * i + 1], xj = v[2 * j], yj = v[2 * j + 1];
        if ((yi > y) != (yj > y) && x < (xj - xi) * (y - yi) / (yj - yi) + xi) in = !in;
        d = min(d, pt_seg(x, y, xi, yi, xj, yj));
    }
    return in ? 0 : d;
}
void bounds(const Shape& s, double r, int& x0, int& y0, int& x1, int& y1) {
    double a = 1e9, b = 1e9, c = -1e9, d = -1e9;
    const auto& v = s.v;
    if (s.kind == 'C') { a = v[0] - v[2]; b = v[1] - v[2]; c = v[0] + v[2]; d = v[1] + v[2]; }
    else {
        size_t n = s.kind == 'P' ? v.size() : 4;
        double e = s.kind == 'S' ? v[4] / 2 : 0;
        for (size_t i = 0; i < n; i += 2) {
            a = min(a, v[i] - e); c = max(c, v[i] + e);
            b = min(b, v[i + 1] - e); d = max(d, v[i + 1] + e);
        }
    }
    auto g = [&](double q, bool up) {
        double k = (q + half_board) / pitch;
        return max(0, min(N - 1, (int)(up ? ceil(k) : floor(k))));
    };
    x0 = g(a - r, false); y0 = g(b - r, false); x1 = g(c + r, true); y1 = g(d + r, true);
}
template <class Fn> void paint(const Shape& s, double r, Fn fn) {   // cells closer than r (or inside)
    int x0, y0, x1, y1;
    bounds(s, r, x0, y0, x1, y1);
    for (int y = y0; y <= y1; y++)
        for (int x = x0; x <= x1; x++) {
            double d = dist(s, x * pitch - half_board, y * pitch - half_board);
            if (d < r - 1e-6 || d == 0) fn(cell(x, y));
        }
}

// centre-to-centre distance two routed items need; raised a little where parallel diagonals on
// the grid would otherwise come closer between grid points than at them
double need(const Type& a, const Type& b) {
    double r = a.w / 2 + b.w / 2 + max(a.clr, b.clr), h = pitch / sqrt(2.0);
    for (int k = 1; k < 60; k += 2)
        if (k * h < r - 1e-9 && hypot(k * h, h) >= r - 1e-9) return hypot(k * h, h) + 1e-5;
    return r;
}
vector<vector<vector<int>>> disc;      // [routed type][queried type] -> cell offsets (dy * 4096 + dx)
void make_discs() {
    int T = types.size();
    disc.assign(T, vector<vector<int>>(T));
    for (int a = 0; a < T; a++)
        for (int b = 0; b < T; b++) {
            double r = need(types[a], types[b]);
            int k = (int)ceil(r / pitch);
            for (int y = -k; y <= k; y++)
                for (int x = -k; x <= k; x++)
                    if (hypot(x, y) * pitch < r - 1e-6 || (!x && !y))
                        disc[a][b].push_back((y + 64) * 4096 + (x + 64));
        }
}

// ------------------------------------------------------------------ occupancy of routed nets
vector<int> mark;                      // last net stamp per [type][layer][cell]
int stamp_id = 0;
void stamp(Net& n, int sign) {
    stamp_id++;
    auto put = [&](int a, int layer, int c) {
        int cx = c % N, cy = c / N;
        for (size_t b = 0; b < types.size(); b++)
            for (int o : disc[a][b]) {
                int x = cx + (o % 4096) - 64, y = cy + (o / 4096) - 64;
                if (x < 0 || y < 0 || x >= N || y >= N) continue;
                size_t k = at((int)b, layer, cell(x, y));
                if (mark[k] == stamp_id) continue;
                mark[k] = stamp_id;
                occ[k] += sign;
            }
    };
    for (auto& p : n.paths)
        for (auto& s : p)
            if (s.type >= 0) put(s.type, s.layer, s.cell);
    for (int v : n.vias)
        for (int l = 0; l < L; l++) put(n.via, l, v);
}

// ------------------------------------------------------------------ search
struct Node { float f; uint32_t s; bool operator<(const Node& o) const { return f > o.f; } };
vector<float> cost_;
vector<uint32_t> seen;
vector<uint8_t> from_;                 // 0..7 step direction before, 8..11 layer before, 255 start
vector<int8_t> type_at;
uint32_t round_ = 0;
vector<uint32_t> goal;                 // [layer][cell] == goal_id when it is a goal
uint32_t goal_id = 0;
double pres = 0.5;
bool hard = false;                     // final pass: never overlap another net

inline uint32_t sid(int l, int c, int d) { return (uint32_t)((((size_t)l * N * N) + c) * 9 + d); }

vector<int> banned;                                       // via spots refused for the current path

bool via_ok(int n, int c) {
    if (no_via[c] || find(banned.begin(), banned.end(), c) != banned.end()) return false;
    for (int l = 0; l < L; l++) {
        int o = own[at(nets[n].via, l, c)];
        if (o != 0 && o != n) return false;
    }
    for (int v : nets[n].vias) {       // holes of the same net also need 0.2 mm between them
        double d = hypot(v % N - c % N, v / N - c / N) * pitch;
        if (v != c && d < via_drill + 0.2 - 1e-6) return false;
    }
    return true;
}
float via_price(int n, int c) {
    int o = 0;
    float h = 0;
    for (int l = 0; l < L; l++) { o += occ[at(nets[n].via, l, c)]; h += hist_[at(l, c)]; }
    if (hard && o) return -1;
    return (float)(via_cost * (1 + h) * (1 + pres * o));
}

// route from the copper piece `src` to any goal cell (or a via into the plane)
bool search(int n, const vector<pair<int, int>>& src, const int box[4], vector<Step>& out) {
    Net& net = nets[n];
    round_++;
    priority_queue<Node> q;
    bool plane = net.plane >= 0;
    auto h = [&](int c) -> float {
        if (plane) return 0;
        int x = c % N, y = c / N;
        int dx = max({box[0] - x, 0, x - box[2]}), dy = max({box[1] - y, 0, y - box[3]});
        return (float)(max(dx, dy) + 0.41421356 * min(dx, dy));
    };
    auto price = [&](int l, int c, int& best) -> float {
        float b = -1;
        double mult = 1;
        if (net.fast && fence[at(l, c)]) return b;
        for (int t : net.types) {
            int o = own[at(t, l, c)];
            if (o == 0 || o == n) {
                int k = occ[at(t, l, c)];
                if (!(hard && k)) {
                    float v = (float)(mult * layer_cost[l] * (1 + hist_[at(l, c)]) * (1 + pres * k));
                    if (b < 0 || v < b) { b = v; best = t; }
                }
            }
            mult *= 1.35;
        }
        return b;
    };
    auto push = [&](int l, int c, int d, float g, int fr, int t) {
        uint32_t s = sid(l, c, d);
        if (seen[s] == round_ && cost_[s] <= g) return;
        seen[s] = round_;
        cost_[s] = g;
        from_[s] = (uint8_t)fr;
        type_at[s] = (int8_t)t;
        q.push({g + h(c), s});
    };
    for (auto& [l, c] : src) {
        int t = net.types[0];
        if (price(l, c, t) >= 0) push(l, c, 8, 0, 255, t);
    }
    while (!q.empty()) {
        Node top = q.top();
        q.pop();
        uint32_t s = top.s;
        int d = s % 9, r = s / 9, l = r / (N * N), c = r % (N * N);
        float g = cost_[s];
        if (top.f > g + h(c) + 1e-3f) continue;
        bool done = goal[at(l, c)] == goal_id;
        if (l == 1) done = true;                         // reached the plane through a via
        if (done) {
            out.clear();
            uint32_t k = s;
            while (true) {
                int kd = k % 9, kr = k / 9, kl = kr / (N * N), kc = kr % (N * N);
                out.push_back({kc, (int8_t)kl, type_at[k]});
                int fr = from_[k];
                if (fr == 255) break;
                if (fr >= 16) {                             // came through a via
                    int pl = (fr - 16) / 9, pd = (fr - 16) % 9;
                    k = sid(pl, kc, pd);
                } else {
                    int pd = fr;
                    int pc = cell(kc % N - DX[kd], kc / N - DY[kd]);
                    k = sid(kl, pc, pd);
                }
            }
            reverse(out.begin(), out.end());
            return true;
        }
        int x = c % N, y = c / N;
        for (int k = 0; k < 8; k++) {
            float bend = 0;
            if (d < 8) {
                int t = abs(k - d);
                t = min(t, 8 - t);
                if (t > 2) continue;
                bend = t == 0 ? 0.f : (t == 1 ? 0.4f : 4.f);
            }
            int nx = x + DX[k], ny = y + DY[k];
            if (nx < 0 || ny < 0 || nx >= N || ny >= N) continue;
            int nc = cell(nx, ny), t = -1;
            float p = price(l, nc, t);
            if (p < 0) continue;
            push(l, nc, k, g + DLEN[k] * p + bend, d, t);
        }
        if (via_ok(n, c)) {
            float v = via_price(n, c);
            if (v >= 0) {
                if (plane && plane_net[at(net.plane, c)] == n) push(1, c, 8, g + v, 16 + l * 9 + d, -1);
                for (int m = 0; m < L; m++) {
                    if (m == l || m == 1 || layer_cost[m] > 1e6) continue;
                    int t = -1;
                    float p = price(m, c, t);
                    if (p >= 0) push(m, c, 8, g + v + p, 16 + l * 9 + d, t);
                }
            }
        }
    }
    return false;
}

struct Piece { vector<pair<int, int>> cells; int box[4] = {1 << 30, 1 << 30, -1, -1}; bool pad = false, plane = false; };
vector<vector<Piece>> pieces;          // fixed copper of each net, split into connected pieces

void grow(int box[4], int c) {
    int x = c % N, y = c / N;
    box[0] = min(box[0], x); box[1] = min(box[1], y);
    box[2] = max(box[2], x); box[3] = max(box[3], y);
}

void route_net(int n) {
    Net& net = nets[n];
    net.paths.clear();
    net.vias.clear();
    net.failed = false;
    auto& P = pieces[n];
    if (P.size() < 2 && !(P.size() == 1 && net.plane >= 0)) return;
    vector<char> joined(P.size(), 0);
    int box[4] = {1 << 30, 1 << 30, -1, -1};
    goal_id++;
    auto join = [&](size_t i) {
        joined[i] = 1;
        for (auto& [l, c] : P[i].cells) { goal[at(l, c)] = goal_id; grow(box, c); }
    };
    if (net.plane >= 0) { for (size_t i = 0; i < P.size(); i++) if (P[i].plane) join(i); }
    else {
        size_t big = 0;
        for (size_t i = 0; i < P.size(); i++) if (P[i].cells.size() > P[big].cells.size()) big = i;
        join(big);
    }
    while (true) {
        int best = -1;
        double bd = 1e18;
        for (size_t i = 0; i < P.size(); i++) {
            if (joined[i]) continue;
            double dx = max({box[0] - P[i].box[2], 0, P[i].box[0] - box[2]});
            double dy = max({box[1] - P[i].box[3], 0, P[i].box[1] - box[3]});
            double d = net.plane >= 0 ? (double)P[i].cells.size() : dx + dy;
            if (d < bd) { bd = d; best = (int)i; }
        }
        if (best < 0) break;
        vector<Step> path;
        // two vias inside one path can still end up too close: refuse the second and search again
        banned.clear();
        bool found = search(n, P[best].cells, box, path);
        for (int tries = 0; found && tries < 20; tries++) {
            vector<int> holes;
            int bad = -1;
            for (size_t i = 1; i < path.size() && bad < 0; i++) {
                if (path[i].layer == path[i - 1].layer) continue;
                int c = path[i].cell;
                for (int v : holes)
                    if (v != c && hypot(v % N - c % N, v / N - c / N) * pitch < via_drill + 0.2 - 1e-6) bad = c;
                holes.push_back(c);
            }
            if (bad < 0) break;
            banned.push_back(bad);
            found = search(n, P[best].cells, box, path);
        }
        banned.clear();
        if (!found) { net.failed = true; net.stuck = P[best].cells[0]; joined[best] = 1; continue; }
        join(best);
        for (size_t i = 0; i < path.size(); i++) {
            if (path[i].layer == 1) continue;
            goal[at(path[i].layer, path[i].cell)] = goal_id;
            grow(box, path[i].cell);
        }
        for (size_t i = 1; i < path.size(); i++)
            if (path[i].layer != path[i - 1].layer) {
                int c = path[i].cell;
                if (find(net.vias.begin(), net.vias.end(), c) == net.vias.end()) net.vias.push_back(c);
                for (int l = 0; l < L; l++) if (l != 1) goal[at(l, c)] = goal_id;
            }
        net.paths.push_back(path);
        // a path that ended on another loose piece joins it as well
        for (size_t i = 0; i < P.size(); i++)
            if (!joined[i])
                for (auto& [l, c] : P[i].cells)
                    if (goal[at(l, c)] == goal_id) { join(i); break; }
    }
}

int conflicts(Net& n, bool learn) {
    int k = 0;
    for (auto& p : n.paths)
        for (auto& s : p)
            if (s.type >= 0 && occ[at(s.type, s.layer, s.cell)] > 1) {
                k++;
                if (learn) hist_[at(s.layer, s.cell)] += 0.4f;
            }
    for (int v : n.vias)
        for (int l = 0; l < L; l++)
            if (occ[at(n.via, l, v)] > 1) {
                k++;
                if (learn) hist_[at(l, v)] += 0.4f;
            }
    return k;
}

int main(int argc, char** argv) {
    ifstream in(argv[1]);
    string line, key;
    int rounds = argc > 3 ? atoi(argv[3]) : 80;
    nets.push_back({});
    vector<tuple<int, vector<double>>> planes;
    vector<vector<double>> fences;    // layer, half width, x0, y0, x1, y1
    while (getline(in, line)) {
        istringstream s(line);
        if (!(s >> key)) continue;
        if (key == "grid") { s >> pitch >> half_board; N = (int)lround(2 * half_board / pitch) + 1; }
        else if (key == "type") { Type t; s >> t.w >> t.clr; types.push_back(t); }
        else if (key == "via") { s >> via_d >> via_drill >> via_cost >> via_clr >> via_clr2; }
        else if (key == "cost") { for (auto& c : layer_cost) s >> c; }
        else if (key == "net") {
            Net n; int k, t;
            s >> n.name >> n.plane >> n.weight >> n.fast >> k;
            while (k-- && s >> t) n.types.push_back(t);
            nets.push_back(n);
        } else if (key == "plane") {
            int n; double v; vector<double> p;
            s >> n; while (s >> v) p.push_back(v);
            planes.push_back({n, p});
        } else if (key == "fence") {
            double v; vector<double> p;
            while (s >> v) p.push_back(v);
            fences.push_back(p);
        } else {                      // shape: kind net mask flag clearance values...
            Shape h; h.kind = key[0];
            double v;
            s >> h.net >> h.mask >> h.flag;
            while (s >> v) h.v.push_back(v);
            shapes.push_back(h);
        }
    }
    VT = (int)types.size();
    types.push_back({via_d, via_clr});
    types.push_back({via_d, via_clr2});
    for (auto& n : nets) {
        double c = 0;
        for (int t : n.types) c = max(c, types[t].clr);
        n.via = c > via_clr ? VT + 1 : VT;
    }
    size_t A = (size_t)N * N;
    own.assign(types.size() * L * A, 0);
    occ.assign(types.size() * L * A, 0);
    mark.assign(types.size() * L * A, 0);
    hist_.assign(L * A, 0);
    copper.assign(L * A, 0);
    comp.assign(L * A, -1);
    no_via.assign(A, 0);
    plane_net.assign(L * A, 0);
    fence.assign(L * A, 0);
    for (auto& f : fences)
        paint(Shape{'S', 0, 0, {f[2], f[3], f[4], f[5], 0}, 0}, f[1], [&](int k) { fence[at((int)f[0], k)] = 1; });
    goal.assign(L * A, 0);
    cost_.resize(L * A * 9); seen.assign(L * A * 9, 0); from_.resize(L * A * 9); type_at.resize(L * A * 9);
    make_discs();
    // fixed obstacles. flag: 1 surface pad, 2 plated hole pad, 4 via, 8 bare hole or keepout,
    // 16 keepout for vias only; the first value of v is the shape's own clearance
    for (auto& s : shapes) {
        double clr = s.v[0];
        s.v.erase(s.v.begin());
        for (int l = 0; l < L; l++) {
            if (!(s.mask >> l & 1)) continue;
            for (size_t t = 0; t < types.size(); t++) {
                if ((s.flag & 16) && (int)t < VT) continue;
                double c = (s.flag & 8) ? clr : max(clr, types[t].clr) + 0.003;
                paint(s, types[t].w / 2 + c, [&](int k) {
                    int16_t& o = own[at((int)t, l, k)];
                    int n = s.net ? s.net : -1;
                    o = (o == 0 || o == n) ? n : -1;
                });
            }
            if (s.net > 0 && !(s.flag & 24)) paint(s, 0, [&](int k) { copper[at(l, k)] = s.net; });
        }
        if (s.flag & 1) paint(s, via_d / 2 + 0.02, [&](int k) { no_via[k] = 1; });
        if (s.flag & 6) {
            double hole = s.v.back();  // drill diameter comes last
            Shape c = s;
            double x = s.kind == 'C' ? s.v[0] : (s.v[0] + s.v[2]) / 2, y = s.kind == 'C' ? s.v[1] : (s.v[1] + s.v[3]) / 2;
            if (s.flag & 4) { c.kind = 'C'; c.v = {x, y, hole / 2}; }
            paint(c, via_drill / 2 + 0.2, [&](int k) { no_via[k] = 1; });
        }
    }
    for (auto& [n, p] : planes) {
        Shape s{'P', n, 0, p, 0};
        // a later plane replaces an earlier one inside its outline; near the outline neither counts
        paint(s, via_d / 2 + 0.3, [&](int k) { plane_net[at(nets[n].plane, k)] = 0; });
        paint(s, 0, [&](int k) {
            double d = 1e9; int m = (int)p.size() / 2;
            for (int i = 0, j = m - 1; i < m; j = i++) d = min(d, pt_seg(px(k), py(k), p[2 * i], p[2 * i + 1], p[2 * j], p[2 * j + 1]));
            if (d > via_d / 2 + 0.1) plane_net[at(nets[n].plane, k)] = (int16_t)n;
        });
    }
    // connected pieces of the fixed copper
    pieces.resize(nets.size());
    vector<int> hub(A, 0);             // cells where a via or plated hole joins the layers
    for (auto& s : shapes) if (s.flag & 6) paint(s, 0, [&](int k) { hub[k] = s.net; });
    for (int l = 0; l < L; l++)
        for (size_t c = 0; c < A; c++) {
            int n = copper[at(l, (int)c)];
            if (n <= 0 || comp[at(l, (int)c)] >= 0) continue;
            int id = (int)pieces[n].size();
            Piece P;
            vector<pair<int, int>> todo{{l, (int)c}};
            comp[at(l, (int)c)] = id;
            while (!todo.empty()) {
                auto [a, k] = todo.back();
                todo.pop_back();
                P.cells.push_back({a, k});
                grow(P.box, k);
                for (int d = 0; d < 8; d++) {
                    int x = k % N + DX[d], y = k / N + DY[d];
                    if (x < 0 || y < 0 || x >= N || y >= N) continue;
                    size_t m = at(a, cell(x, y));
                    if (copper[m] == n && comp[m] < 0) { comp[m] = id; todo.push_back({a, cell(x, y)}); }
                }
                if (hub[k] == n) {
                    if (nets[n].plane >= 0 && plane_net[at(nets[n].plane, k)] == n) P.plane = true;
                    for (int b = 0; b < L; b++) {
                        size_t m = at(b, k);
                        if (copper[m] == n && comp[m] < 0) { comp[m] = id; todo.push_back({b, k}); }
                    }
                }
            }
            pieces[n].push_back(P);
        }
    vector<int> order;
    int pins = 0;
    for (size_t n = 1; n < nets.size(); n++) { order.push_back((int)n); pins += (int)pieces[n].size(); }
    sort(order.begin(), order.end(), [&](int a, int b) { return nets[a].weight > nets[b].weight; });
    fprintf(stderr, "%zu nets, %d copper pieces, grid %d x %d\n", nets.size() - 1, pins, N, N);
    pres = 0.3;
    int bad = -1;
    for (int it = 0; it < rounds; it++) {
        int moved = 0;
        for (int n : order) {
            if (it > 2 && !conflicts(nets[n], false) && !nets[n].failed) continue;
            stamp(nets[n], -1);
            route_net(n);
            stamp(nets[n], +1);
            moved++;
        }
        bad = 0;
        int nb = 0, fail = 0;
        string who;
        for (int n : order) {
            int k = conflicts(nets[n], true);
            bad += k; nb += k > 0; fail += nets[n].failed;
            if ((k || nets[n].failed) && who.size() < 220) who += " " + nets[n].name + (nets[n].failed ? "!" : "");
        }
        fprintf(stderr, "round %d: rerouted %d, nets in conflict %d (%d points), failed %d:%s\n", it, moved, nb, bad, fail, who.c_str());
        if (bad == 0) break;
        pres = min(pres * 1.35, 60.0);
    }
    // what still overlaps is taken out, then every net is rerouted against fixed neighbours
    hard = true;
    fill(hist_.begin(), hist_.end(), 0.f);
    for (int n : order) if (conflicts(nets[n], false)) { stamp(nets[n], -1); nets[n].paths.clear(); nets[n].vias.clear(); stamp(nets[n], +1); }
    for (int pass = 0; pass < 3; pass++)
        for (int n : order) {
            Net old = nets[n];
            stamp(nets[n], -1);
            route_net(n);
            if (nets[n].failed && !old.failed && !old.paths.empty()) nets[n] = old;
            stamp(nets[n], +1);
        }
    ofstream out(argv[2]);
    int open = 0;
    for (int n : order) {
        Net& net = nets[n];
        if (net.failed) { out << "OPEN " << net.name << " " << net.stuck.first << " " << px(net.stuck.second) << " " << py(net.stuck.second) << "\n"; open++; }
        for (int v : net.vias) out << "V " << n << " " << px(v) << " " << py(v) << "\n";
        for (auto& p : net.paths) {
            size_t i = 0;
            while (i + 1 < p.size()) {
                if (p[i].layer != p[i + 1].layer) { i++; continue; }
                int dx = p[i + 1].cell % N - p[i].cell % N, dy = p[i + 1].cell / N - p[i].cell / N;
                auto w = [&](size_t k) { return min(types[p[k].type].w, types[p[k + 1].type].w); };
                double width = w(i);
                size_t j = i + 1;
                while (j + 1 < p.size() && p[j + 1].layer == p[i].layer && p[j + 1].cell % N - p[j].cell % N == dx &&
                       p[j + 1].cell / N - p[j].cell / N == dy && w(j) == width) j++;
                out << "T " << n << " " << (int)p[i].layer << " " << width << " " << px(p[i].cell) << " " << py(p[i].cell)
                    << " " << px(p[j].cell) << " " << py(p[j].cell) << "\n";
                i = j;
            }
        }
    }
    fprintf(stderr, "done: %d nets with an open connection\n", open);
    return 0;
}
