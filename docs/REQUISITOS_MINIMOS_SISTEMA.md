# Requisitos de Sistema — ULTRON Neural v2.3 (Elo & Maya)

> Documento técnico de referência para o site oficial de vendas e para inclusão na próxima revisão do `MANUAL_DO_USUARIO_ELO.pdf`.

---

## 1. Tabela Oficial para o Site e Manual

| Componente | Requisitos Mínimos (Modo Adaptativo / Lite) | Requisitos Recomendados (Fluidez Total 60 FPS) | Configuração Ideal / Ultra (15ª Geração & Multitarefa Pesada) |
| :--- | :--- | :--- | :--- |
| **Sistema Operacional** | Windows 10 (64-bit, versão 20H2 ou superior) | Windows 10 ou Windows 11 (64-bit) | Windows 11 Pro / Home (64-bit atualizado) |
| **Processador (Intel)** | Intel Core i3 / i5 / i7 de **7ª Geração** (ex.: i5-7200U, i5-7400) | Intel Core i5 / i7 de **10ª a 13ª Geração** (ex.: i5-10400, i7-12700) | Intel Core i7 / i9 de **14ª Geração** ou **Intel Core Ultra (Série 2 / 15ª Geração Arrow Lake)** |
| **Processador (AMD)** | AMD **Ryzen 3 1200 / Ryzen 5 1400 ou 2400G** (arquitetura Zen / Zen+) | AMD **Ryzen 5 3600 / 5600X** ou **Ryzen 7 5700G / 5800X** | AMD **Ryzen 7 7700X / 7800X3D** ou **Ryzen 9 9900X (Zen 5)** |
| **Placa de Vídeo (GPU)** | **Intel HD Graphics 620 / 630**, Intel UHD Graphics 620/630 ou AMD Radeon Vega 8 *(integrada — requer WebGL 2.0)* | **Intel Iris Xe Graphics**, AMD Radeon 660M/760M ou dedicada **NVIDIA GTX 1050 Ti / GTX 1650** (2 GB+ VRAM) | **NVIDIA GeForce RTX 3060 / RTX 4060** ou **AMD Radeon RX 6600 / RX 7600** (4 GB+ VRAM dedicados) |
| **Memória RAM** | **8 GB RAM** | **16 GB RAM** (Dual-Channel recomendado para gráficos integrados) | **16 GB a 32 GB RAM** DDR4/DDR5 |
| **Armazenamento** | **1,5 GB livres** em SSD ou HDD (SSD recomendado para abertura rápida) | **2 GB livres em SSD NVMe** | **SSD NVMe M.2** com 4 GB+ livres para cache de mídia, agenda e Diário Neural |
| **Áudio e Rede** | Microfone + saída de áudio; internet banda larga (5 Mbps+) para API Gemini | Headset ou microfone com cancelamento de ruído; internet 20 Mbps+ | Microfone dedicado / USB e conexão fibra estável de baixa latência |

---

## 2. Comportamento em Vídeo Integrado (Intel HD Graphics 620/630 — 7ª Geração em diante)

- **Funciona em Intel HD Graphics sem otimização específica de driver?**
  - **Sim.** O motor visual 3D do Elo (Three.js + WebGL 2.0 sobre Microsoft Edge WebView2) roda em **Intel HD Graphics 620 / 630** (presentes nos processadores Intel de 7ª geração) e **UHD Graphics 620 / 630** (8ª a 10ª geração) sem exigir placa de vídeo dedicada.
  - Em GPUs integradas de entrada (`HD Graphics 620/630`), o orbe de partículas e o busto holográfico 3D operam em torno de **30 a 45 FPS** em resolução padrão.
  - Caso o usuário perceba aquecimento ou uso elevado de GPU em notebooks mais antigos (7ª/8ª geração), o Elo conta com detecção automática de fluidez (`elo-lite-mode`) que reduz a densidade de shaders secundários mantendo o Orbe, a Face 3D, a Agenda e os cards holográficos de ação.
- **Processadores mais novos (11ª a 15ª Geração Intel Core / Core Ultra e Ryzen séries 5000 a 9000):**
  - Nos gráficos integrados modernos (**Intel Iris Xe**, **Intel Arc Graphics** integrados nos novos **Core Ultra / 15ª geração** e **AMD Radeon 600M/700M/800M**), o Elo já atinge **60 FPS constantes** com folga.
- **Placa de vídeo ideal para experiência máxima:**
  - Qualquer GPU dedicada a partir de uma **NVIDIA GeForce GTX 1650 / RTX 3050 / RTX 4060** (ou **AMD Radeon RX 6600**) entrega **60 FPS cravados em tela cheia** com morph facial instantâneo, projeções planetárias 3D e animações simultâneas ao redor do corpo com uso mínimo da CPU principal.

---

## 3. Resumo Curto para Seção de Download / Rodapé do PDF

- **Mínimo:** Windows 10 64-bit | Intel Core 7ª Geração ou AMD Ryzen série 1000/2000 | Intel HD Graphics 620 / AMD Vega 8 | 8 GB RAM | 1,5 GB de espaço.
- **Recomendado:** Windows 10/11 64-bit | Intel Core 10ª–15ª Geração (Core Ultra) ou AMD Ryzen série 3000–9000 | Intel Iris Xe, GTX 1650 ou RTX 3050+ | 16 GB RAM | SSD NVMe.
