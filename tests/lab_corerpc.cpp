// Driven by test_lab_corerpc.py. Uses a throwaway testnet profile only.
#include <nunchuk.h>
#include <chrono>
#include <condition_variable>
#include <iostream>
#include <mutex>
#include <thread>
using namespace nunchuk;

int main(int argc, char** argv) {
  if (argc < 4) return 2;
  std::string mode = argv[1], arg = argc > 4 ? argv[4] : "";
  std::mutex mutex;
  std::condition_variable changed;
  bool online = false;
  try {
    if (mode == "bbqr") {
      try {
        for (auto&& part : Utils::ExportBBQRTransaction(arg))
          std::cout << "part " << part << std::endl;
      } catch (const BaseException& e) {
        std::cout << "bbqr error " << e.code() << std::endl;
      }
      std::cout << "done" << std::endl;
      return 0;
    }
    AppSettings settings;
    settings.set_chain(Chain::TESTNET);
    settings.set_backend_type(BackendType::CORERPC);
    settings.set_corerpc_host("127.0.0.1");
    settings.set_corerpc_port(std::stoi(argv[2]));
    settings.set_corerpc_username("synthetic");
    settings.set_corerpc_password("synthetic");
    settings.set_storage_path(argv[3]);
    auto lab = MakeNunchuk(settings);
    lab->AddBlockchainConnectionListener([&](ConnectionStatus s, int percent) {
      std::lock_guard<std::mutex> lock(mutex);
      std::cout << "status " << int(s) << " " << percent << std::endl;
      if (s == ConnectionStatus::ONLINE) online = true;
      changed.notify_all();
    });
    if (mode == "create") {
      auto master = lab->CreateSoftwareSigner(
          "test", Utils::GenerateMnemonic(12), "", [](int) { return false; });
      auto signer = lab->GetSignerFromMasterSigner(
          master.get_id(), WalletType::SINGLE_SIG, AddressType::NATIVE_SEGWIT, 0);
      auto wallet = lab->CreateWallet("test", 1, 1, {signer},
                                      AddressType::NATIVE_SEGWIT, false);
      for (bool internal : {false, true})
        for (int i = 0; i < 5; i++)
          std::cout << "new " << internal << " "
                    << lab->NewAddress(wallet.get_id(), internal) << std::endl;
    } else {
      auto id = lab->GetWallets().at(0).get_id();
      if (mode == "mark") {
        if (!lab->MarkAddressAsUsed(id, arg)) return 1;
      } else {
        std::unique_lock<std::mutex> lock(mutex);
        if (!changed.wait_for(lock, std::chrono::seconds(35), [&] { return online; }))
          throw std::runtime_error("never online");
        lock.unlock();
        if (mode == "rescan") {
          try {
            lab->RescanBlockchain(1);
            std::cout << "rescan ok" << std::endl;
          } catch (const BaseException& e) {
            std::cout << "rescan error " << e.code() << std::endl;
          }
        }
      }
    }
    // Leave the cache and read what a restarted application would show.
    if (mode == "list" || mode == "sync") {
      auto id = lab->GetWallets().at(0).get_id();
      for (bool internal : {false, true})
        for (bool used : {false, true})
          for (auto&& a : lab->GetAddresses(id, used, internal))
            std::cout << "address " << internal << " " << used << " " << a
                      << std::endl;
    }
    std::cout << "done" << std::endl;
  } catch (const std::exception& e) {
    std::cout << "FAIL " << e.what() << std::endl;
    return 1;
  }
}
