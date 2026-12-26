#pragma once

// The wallet reports its balance every minute even when nothing changed. These
// checks let the coin list survive such a refresh. Coin is an UnspentOutput.
namespace LabCoins {
// A chosen coin stays chosen, also once confirmed, until a transaction uses it.
template <typename Coin>
bool keepSelection(const Coin &before, const Coin &now) {
    using Status = decltype(now.get_status());
    return before.get_txid() == now.get_txid() && before.get_vout() == now.get_vout()
           && (before.get_status() == now.get_status() || now.get_status() == Status::CONFIRMED);
}
template <typename Coin>
bool same(const Coin &before, const Coin &now) {
    return keepSelection(before, now)
           && before.get_status() == now.get_status()
           && before.get_address() == now.get_address()
           && before.get_amount() == now.get_amount()
           && before.get_height() == now.get_height()
           && before.get_memo() == now.get_memo()
           && before.is_change() == now.is_change()
           && before.is_locked() == now.is_locked()
           && before.get_tags() == now.get_tags()
           && before.get_collections() == now.get_collections()
           && before.get_blocktime() == now.get_blocktime()
           && before.get_schedule_time() == now.get_schedule_time()
           && before.get_timelocks() == now.get_timelocks()
           && before.get_lock_based() == now.get_lock_based();
}
// Without inputs the library picks coins itself, so a chosen set must be whole.
inline bool complete(int chosen, int available) {
    return chosen <= 0 || chosen == available;
}
}
