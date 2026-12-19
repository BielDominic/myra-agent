# Publicação de binários e workflow — o que falta no GitHub

Estado verificado na `main` remota em 2026-12-09 (commit `00ac9248`).

## Por que não subiram pelo Muse

O conector GitHub disponível só publica **texto UTF-8** (snapshot
`push_files` e `create_or_update_file`); binários (PNG/JPG/WOFF2/ICO/ICNS)
são rejeitados. E o app GitHub não tem permissão de **workflows**
(403 conhecido), por isso `.github/workflows/secret-scanning.yml`
também não subiu — na `main` remota só existe `tests.yml`.

Nada disto está fingido como publicado. A interface degrada com
honestidade sem os binários: logo em **SVG** (texto, já na `main`),
fontes com fallback do sistema até os WOFF2 chegarem.

## Ausentes na main remota (14 ficheiros)

| Ficheiro | Bytes | SHA-256 |
|---|---:|---|
| `src/assets/myra-logo.png` | 126983 | `c7ba3d514a3d1a7c8e6557afb080c0e0ed1d7c64be161692aa5d538f3e79018a` |
| `docs/assets/myra-logo.png` | 126983 | `c7ba3d514a3d1a7c8e6557afb080c0e0ed1d7c64be161692aa5d538f3e79018a` |
| `src/assets/myra-logo-source.jpg` | 100948 | `1191511fa3448ac22464aceed7e06128052e48106eabbbc959fd22db71c736a0` |
| `src/assets/fonts/michroma-latin.woff2` | 17908 | `754fdb31c9906e82cf9c0ecb1d0b528073818fc2c418a39932c83a34cca027b6` |
| `src/assets/fonts/michroma-latin-ext.woff2` | 14456 | `389fd1a84c8a275eea953ff215a11396982d8091591075733af086b400a9b2c5` |
| `src/assets/fonts/sora-latin.woff2` | 25284 | `811e11966d29f3a01fcb19b087b61ac067d380665a55aebb7fcdf2cda95e4a93` |
| `src/assets/fonts/sora-latin-ext.woff2` | 12156 | `08e1ba85bcb55277782f56766af09467dfe18cbeea49704203100c5797ac4cc5` |
| `clients/webui-custom/Favicons/apple-touch-icon.png` | 22351 | `a4b79b1aa45f0a88e70a107d9e7947ee1862fb933006507c1d6939716a1e2ea5` |
| `clients/webui-custom/Favicons/favicon-16x16.png` | 682 | `c1ea172c053b7055acbb6a400945b7b49fee8dd1652356708c387842c3e4cf27` |
| `clients/webui-custom/Favicons/favicon-32x32.png` | 1813 | `95c910f61897b1be227aa0bfb0738b34f50ab71fcb714d58ddca89c70cf07e5a` |
| `clients/webui-custom/Favicons/favicon-96x96.png` | 8555 | `186e74a31714cfd22205202848b5031727e0d68b18bfbf6899899b6d644d6b51` |
| `clients/webui-custom/Favicons/favicon.ico` | 64475 | `5e307f9b0b3708bd88caf6b78f6fde5a48bb3370cd2f41c891a1e9fcb526203d` |
| `clients/webui-custom/Favicons/favicon.png` | 126983 | `c7ba3d514a3d1a7c8e6557afb080c0e0ed1d7c64be161692aa5d538f3e79018a` |
| `clients/webui-custom/Favicons/logo.png` | 126983 | `c7ba3d514a3d1a7c8e6557afb080c0e0ed1d7c64be161692aa5d538f3e79018a` |

## Desatualizados na main remota — ícones antigos (16 ficheiros)

Os tamanhos remotos diferem dos locais: são os ícones da identidade
antiga. Substituir pelos locais abaixo.

| Ficheiro | Bytes | SHA-256 |
|---|---:|---|
| `src-tauri/icons/128x128.png` | 13132 | `d4095443686b9b11e12bc5e9981032ec892cff2d0e6a59215c69da22b57c3047` |
| `src-tauri/icons/128x128@2x.png` | 39943 | `eb6a54632968d6907a235fe8128d4f06a45eeabab882385ea4ca90621140082f` |
| `src-tauri/icons/32x32.png` | 1813 | `95c910f61897b1be227aa0bfb0738b34f50ab71fcb714d58ddca89c70cf07e5a` |
| `src-tauri/icons/Square107x107Logo.png` | 10135 | `093f63273d3d03dfb6cfdb3d29c7db0bf9ab9c5f4a9c225aabb71ab7bcd60b2a` |
| `src-tauri/icons/Square142x142Logo.png` | 15415 | `dd76793de954b9b55371c0a65ab97207cfe79e1726f547e8165ea39f1a5cc2bb` |
| `src-tauri/icons/Square150x150Logo.png` | 16695 | `610ea9a3604cc53b9f5f92883777c13346fe015c47a62b5533994baeb9e8a9e8` |
| `src-tauri/icons/Square284x284Logo.png` | 47953 | `0e9f0674dbbc559bafbc770002feb18eb03ce71bc3f84c6c331df477bfe2cde5` |
| `src-tauri/icons/Square30x30Logo.png` | 1674 | `7d0d303518a0bc9533d1c36b89a888bd50a87814417e50d0c689e0cabc861514` |
| `src-tauri/icons/Square310x310Logo.png` | 55837 | `14ee5d0d10b87af1e854dcd9bebbee49a241b1b41061dcf86dbed3e2ec9e0b46` |
| `src-tauri/icons/Square44x44Logo.png` | 2864 | `f96a336b670f46aa0806e449eb19f3a05493a994bc6418302d449ede6919eefb` |
| `src-tauri/icons/Square71x71Logo.png` | 5418 | `81a75e93c51cdf6ebd3177586608da0f6d68004edbec1c4cf4df15b85156be2d` |
| `src-tauri/icons/Square89x89Logo.png` | 7701 | `c4437ef63b51e26d01fa5f07974a3241a57efeeb3598bee1f6d291a317d70c4b` |
| `src-tauri/icons/StoreLogo.png` | 3459 | `394ba5e30a3a331e5ccd0dbf9c0f0e2ed0a6b7c5e69cbd93b1c1342044640e69` |
| `src-tauri/icons/icon.icns` | 653245 | `578116c73c7867cbe044b81173c9737d5743fa636cc0075011c88f76ea0252da` |
| `src-tauri/icons/icon.ico` | 64475 | `5e307f9b0b3708bd88caf6b78f6fde5a48bb3370cd2f41c891a1e9fcb526203d` |
| `src-tauri/icons/icon.png` | 126983 | `c7ba3d514a3d1a7c8e6557afb080c0e0ed1d7c64be161692aa5d538f3e79018a` |

## Como publicar (1 minuto, na máquina do dono)

Na pasta do projeto, com a branch `novas-funcoes` atualizada:

```powershell
git checkout novas-funcoes
git add src/assets docs/assets src-tauri/icons clients/webui-custom/Favicons .github/workflows/secret-scanning.yml
git commit -m "assets: logo/fontes/icones preto-branco + secret scanning"
git push origin novas-funcoes
```

Depois abrir/mergear o PR para `main` (ou pedir ao Muse para mergear).
Conferir com os SHA-256 acima: `Get-FileHash <ficheiro> -Algorithm SHA256`.
