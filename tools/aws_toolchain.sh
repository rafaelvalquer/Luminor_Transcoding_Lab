#!/usr/bin/env bash
set -euo pipefail

toolchain=$(realpath -m "${1:?pass a fresh toolchain directory}")
mkdir "$toolchain"
mkdir "$toolchain/packages" "$toolchain/root" "$toolchain/bin"
cd "$toolchain/packages"

# Download exact versions from APT's local indexes and extract them into the run.
gcc_version=$(dpkg-query -W -f='${Version}' gcc-14)
apt-get download "g++-14-x86-64-linux-gnu=$gcc_version" \
    "libstdc++-14-dev=$gcc_version" cmake cmake-data ninja-build \
    libarchive13t64 libjsoncpp26 librhash1
sha256sum ./*.deb > checksums.sha256
for package in ./*.deb; do
    dpkg-deb -f "$package" Package Version Architecture
    dpkg-deb -x "$package" "$toolchain/root"
done

private_usr="$toolchain/root/usr"
# GCC's C++ driver is relocated, while the matching linker plugin and LTO
# wrapper are already installed with the system GCC package.
linker_plugin=$(gcc -print-file-name=liblto_plugin.so)
lto_wrapper=$(gcc -print-prog-name=lto-wrapper)
test -f "$linker_plugin" && test -x "$lto_wrapper"
gcc_support=$(dirname "$linker_plugin")
gcc_libexec=$(dirname "$lto_wrapper")
cat >"$toolchain/bin/g++" <<EOF
#!/usr/bin/env bash
exec "$private_usr/bin/x86_64-linux-gnu-g++-14" \
    -isystem "$private_usr/include/c++/14" \
    -isystem "$private_usr/include/x86_64-linux-gnu/c++/14" \
    -isystem "$private_usr/include/c++/14/backward" \
    -B"$gcc_support/" \
    -B"$gcc_libexec/" \
    -L"$private_usr/lib/gcc/x86_64-linux-gnu/14" "\$@"
EOF
cat >"$toolchain/bin/cmake" <<EOF
#!/usr/bin/env bash
export LD_LIBRARY_PATH="$private_usr/lib/x86_64-linux-gnu"
exec "$private_usr/bin/cmake" "\$@"
EOF
cat >"$toolchain/bin/ctest" <<EOF
#!/usr/bin/env bash
export LD_LIBRARY_PATH="$private_usr/lib/x86_64-linux-gnu"
exec "$private_usr/bin/ctest" "\$@"
EOF
ln -s "$private_usr/bin/ninja" "$toolchain/bin/ninja"
chmod +x "$toolchain/bin/g++" "$toolchain/bin/cmake" "$toolchain/bin/ctest"
"$toolchain/bin/g++" --version
printf 'int main() { return 0; }\n' | "$toolchain/bin/g++" -flto -x c++ - -o "$toolchain/lto-check"
"$toolchain/lto-check"
"$toolchain/bin/cmake" --version
"$toolchain/bin/ninja" --version
