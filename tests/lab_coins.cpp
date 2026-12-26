#include "../app/LabCoins.h"
#include <cstdio>
#include <functional>
#include <string>
#include <vector>
enum class Status { INCOMING, CONFIRMED, OUTGOING };
struct Coin {
    Status status{Status::INCOMING};
    std::string txid{"a"}, address{"b"}, memo{"m"};
    int vout{0}, height{5}, based{0};
    long long amount{7}, blocktime{9}, schedule{0};
    bool change{false}, locked{false};
    std::vector<int> tags{1}, collections{2};
    std::vector<long long> timelocks{3};
    auto get_txid() const { return txid; }
    auto get_vout() const { return vout; }
    auto get_status() const { return status; }
    auto get_address() const { return address; }
    auto get_amount() const { return amount; }
    auto get_height() const { return height; }
    auto get_memo() const { return memo; }
    auto is_change() const { return change; }
    auto is_locked() const { return locked; }
    auto get_tags() const { return tags; }
    auto get_collections() const { return collections; }
    auto get_blocktime() const { return blocktime; }
    auto get_schedule_time() const { return schedule; }
    auto get_timelocks() const { return timelocks; }
    auto get_lock_based() const { return based; }
};
int main() {
    const Coin a;
    if (!LabCoins::same(a, a) || !LabCoins::keepSelection(a, a)) { puts("FAIL same coin"); return 1; }
    // Another output of the same transaction and a spent coin lose the selection.
    const std::vector<std::function<void(Coin &)>> other{
        [](Coin &c) { c.txid = "x"; }, [](Coin &c) { c.vout = 1; }, [](Coin &c) { c.status = Status::OUTGOING; }};
    // These must refresh the list but keep the selection.
    const std::vector<std::function<void(Coin &)>> updated{
        [](Coin &c) { c.address = "x"; }, [](Coin &c) { c.amount = 1; }, [](Coin &c) { c.height = 6; },
        [](Coin &c) { c.memo = "x"; }, [](Coin &c) { c.change = true; }, [](Coin &c) { c.locked = true; },
        [](Coin &c) { c.tags = {}; }, [](Coin &c) { c.collections = {}; }, [](Coin &c) { c.blocktime = 1; },
        [](Coin &c) { c.schedule = 1; }, [](Coin &c) { c.timelocks = {}; }, [](Coin &c) { c.based = 1; },
        [](Coin &c) { c.status = Status::CONFIRMED; }};
    for (auto &edit : other) {
        Coin b; edit(b);
        if (LabCoins::same(a, b) || LabCoins::keepSelection(a, b)) { puts("FAIL other coin"); return 1; }
    }
    for (auto &edit : updated) {
        Coin b; edit(b);
        if (LabCoins::same(a, b) || !LabCoins::keepSelection(a, b)) { puts("FAIL updated coin"); return 1; }
    }
    if (!LabCoins::complete(0, 0) || !LabCoins::complete(5, 5) || LabCoins::complete(5, 0)
        || LabCoins::complete(5, 4) || LabCoins::complete(4, 5)) { puts("FAIL complete"); return 1; }
    puts("PASS coins");
}
