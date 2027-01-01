[![GGF Live Assistant](ggf-live-assistant.png)](https://getgoingfast.pro/tools/minicpm-assistant/)

# GGF Live Assistant

[GGF Live Assistant on Get Going Fast](https://getgoingfast.pro/tools/minicpm-assistant/)

## Manual installation for Windows

Run voice, text, camera and selected-window sessions on Windows. The server listens on localhost. Start voice requests microphone access. Stop session ends capture. Close app releases the model.

Tested on RTX 4090 (24 GB) only. Allow 19 GB for models plus build space and 20 GiB reserve. Use Python 3.11 x64, Git, Visual Studio 2022 C++ Build Tools, CMake, Ninja, CUDA Toolkit 12.8 and a compatible NVIDIA driver. Open an x64 Native Tools Command Prompt in a writable directory.

    git clone https://github.com/gjnave/GGF-Live-Assistant.git
    cd GGF-Live-Assistant

    py -3.11 -m venv .venv
    .venv\Scripts\python -m pip install --only-binary=:all: --no-deps -r Live-Assistant/preview1/requirements.lock

Build the pinned MIT engine for Ada. Keep upstream in place for reference audio.

    git clone https://github.com/tc-mb/llama.cpp-omni.git upstream
    git -C upstream checkout --detach 628c5937391bb0a4594c90fc19c30b1600d38ad2
    git -C upstream apply ../engine-source.patch
    cmake -S upstream -B native -G Ninja -DCMAKE_BUILD_TYPE=Release -DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=89 -DLLAMA_OPENSSL=OFF -DLLAMA_BUILD_TESTS=OFF -DBUILD_SHARED_LIBS=OFF -DGGML_NATIVE=OFF -DLLAMA_BUILD_EXAMPLES=OFF
    cmake --build native --target llama-omni-server

    .venv\Scripts\python -B Live-Assistant/preview1/app.py

Open Settings to download. Manual source omits member automation and uses its own basic process adapter. See NOTICES.md.
