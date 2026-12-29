{
  lib,
  fetchFromGitHub,
  rustPlatform,
  apple-sdk_26,
  darwinMinVersionHook,
  llvmPackages,
}:
rustPlatform.buildRustPackage {
  pname = "inferrax";
  version = "0.2.0-unstable-2026-12-29";

  src = fetchFromGitHub {
    owner = "erfanzar";
    repo = "inferrax";
    rev = "74f2b0414d8557fcc804db5e69f66098a23f8f93";
    hash = "sha256-mPVv9j2E21xtSXRZsZOokbK1H+oC7PwlDSz+2l9wchg=";
  };

  cargoHash = "sha256-+97XAncB6FeHZqtcdEwJWTwVi+TM3YNOtLqXghPOCQU=";

  nativeBuildInputs = [ llvmPackages.lld ];

  buildInputs = [
    apple-sdk_26
    (darwinMinVersionHook "26.0")
  ];

  # Workaround while nixpkgs only ships apple-sdk_26: Metal 4.1 shaders are
  # JIT-compiled by the macOS 27+ runtime behind `@available(macOS 27.0, *)`
  # and only require the MTLLanguageVersion4_1 enum constant ((4 << 16) + 1).
  # Remove once nixpkgs provides apple-sdk_27.
  postPatch = ''
    substituteInPlace native/linear.m \
      --replace-fail '#import <Metal/Metal.h>' $'#import <Metal/Metal.h>\n#if !defined(__MAC_OS_X_VERSION_MAX_ALLOWED) || __MAC_OS_X_VERSION_MAX_ALLOWED < 270000\n#define MTLLanguageVersion4_1 ((MTLLanguageVersion)((4 << 16) + 1))\n#endif' \
      --replace-fail '__MAC_OS_X_VERSION_MAX_ALLOWED >= 270000' '__MAC_OS_X_VERSION_MAX_ALLOWED >= 260000'
  '';

  # cctools ld64 (1010.6) traps on apple-sdk_26 stubs; use LLVM lld instead.
  env.RUSTFLAGS = "-C link-arg=-fuse-ld=lld";

  # GPU/Metal tests cannot execute inside the Nix build sandbox.
  doCheck = false;

  meta = {
    description = "Independent Rust + Metal 4.1 LLM inference and serving engine for Apple Silicon";
    homepage = "https://github.com/erfanzar/inferrax";
    license = lib.licenses.mit;
    platforms = [ "aarch64-darwin" ];
    mainProgram = "inferrax";
  };
}
