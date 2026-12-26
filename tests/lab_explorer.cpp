#include "../app/LabExplorer.h"
#include <cstdio>
#define CHECK(x) if (!(x)) { printf("FAIL line %d\n", __LINE__); return 1; }
int main() {
    using namespace LabExplorer;
    const QString tx(64, 'a');
    CHECK(valid("") && valid("http://192.0.2.1:3006") && valid(" http://umbrel.local:3006/ "));
    for (auto bad : {"https://mempool.space", "https://MEMPOOL.space/", "https://www.mempool.space/tx",
                     "http://mempool.space.:80", "umbrel.local:3006", "ftp://umbrel.local", "file:///C:/x",
                     "javascript:alert(1)", "http://user:pw@umbrel.local", "http://umbrel.local?x=1"})
        if (valid(bad)) { printf("FAIL accepted %s\n", bad); return 1; }
    CHECK(txUrl("http://192.0.2.1:3006/", tx, "") == "http://192.0.2.1:3006/tx/" + tx);
    CHECK(txUrl("http://192.0.2.1:3006", tx, "/testnet4") == "http://192.0.2.1:3006/testnet4/tx/" + tx);
    CHECK(txUrl("", tx, "").isEmpty() && txUrl("https://mempool.space", tx, "").isEmpty());
    CHECK(txUrl("http://192.0.2.1", "../x", "").isEmpty() && txUrl("http://192.0.2.1", tx + "\n", "").isEmpty());
    puts("PASS explorer");
}
