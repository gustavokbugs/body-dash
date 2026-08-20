# BodyDash

Jogo *runner* em primeira pessoa para Windows, controlado por uma **webcam
comum**. Você troca de faixa dando passos laterais, pula para passar por
cima das barreiras baixas e agacha para passar por baixo das altas. Toda a
estimativa de pose roda **100% no seu computador** — nenhuma imagem sai da
máquina e o jogo não precisa de internet.

```
   ┌───────────────────────────────────────────────────────────┐
   │  Câmera → PoseProvider → MovementRecognizer → MovementEvent│
   │         → PlayerController → GameWorld                    │
   └───────────────────────────────────────────────────────────┘
```

![Gameplay](docs/screenshots/06-gameplay.png)

| | | |
|---|---|---|
| ![Menu](docs/screenshots/05-menu.png) | ![Tutorial](docs/screenshots/04-tutorial.png) | ![Câmera](docs/screenshots/09-camera.png) |
| Menu | Tutorial jogável | Seleção de câmera com imagem ao vivo |
| ![Histórico](docs/screenshots/12-historico.png) | ![Resultados](docs/screenshots/11-resultados.png) | ![Debug](docs/screenshots/07-debug.png) |
| Histórico e gráficos | Resultados | Modo debug (F3) |

---

## Instalação rápida (build pronta)

1. Descompacte `BodyDash.zip` em qualquer pasta.
2. Execute `BodyDash.exe`.
3. Crie um perfil, faça a calibração rápida e jogue o tutorial.

Não há instalador, não há registro, não há conta. Para desinstalar, apague
a pasta (e, se quiser, a pasta de dados descrita em [Onde ficam meus
dados](#onde-ficam-meus-dados)).

## Instalação a partir do código

Requer **Python 3.11 (64 bits)**.

```bat
scripts\install_windows.bat
scripts\run.bat
```

No Linux/macOS (desenvolvimento; a entrega oficial é Windows):

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt && pip install -e .
python -m bodydash
```

---

## Como jogar

### Preparação do espaço

O jogo assume que **você preparou o espaço físico**. Antes de começar:

- Deixe pelo menos **2 m de espaço livre** para os lados e **1 m** à frente.
- Fique a cerca de **2 a 3 metros** da câmera, com o **corpo inteiro
  visível** (da cabeça aos pés).
- Prefira luz uniforme, sem uma janela forte atrás de você.
- Tire tapetes soltos e objetos do caminho.

### Escolher a câmera e conferir o enquadramento

Menu → **Câmera** (também em *Configurações → Escolher câmera...*). A tela
lista todas as webcams detectadas, marca qual o jogo considera a melhor e
mostra o **enquadramento ao vivo** com o esqueleto detectado sobreposto —
use isso para confirmar que você aparece inteiro antes de jogar. A troca
vale na hora, sem reiniciar o jogo.

Se a lista vier vazia, feche outros programas que estejam usando a webcam e
clique em *Procurar novamente*.

### A imagem da câmera durante o jogo

Por padrão a imagem aparece em miniatura no **canto inferior direito**, para
você notar na hora se saiu do quadro. Em *Configurações → Imagem da câmera*
dá para escolher o tamanho (desligada, pequena, média ou grande), o canto e
se o esqueleto é desenhado por cima.

### Movimentos

| Movimento                | Efeito                                   |
|--------------------------|------------------------------------------|
| Passo lateral à esquerda | Muda para a faixa da esquerda            |
| Passo lateral à direita  | Muda para a faixa da direita             |
| Salto                    | Passa por cima das barreiras baixas      |
| Agachamento              | Passa por baixo das barreiras altas      |
| Corrida parada (joelhos altos) | Aumenta a velocidade — **experimental**, desligado por padrão |

Você **permanece** na faixa para a qual se moveu; não é preciso ficar
deslocado no cômodo. O cenário avança sozinho (Modo Automático).

### Teclado (alternativa e teste)

Pode ser desligado nas Configurações.

| Tecla                         | Ação                    |
|-------------------------------|-------------------------|
| `←` / `A`                     | Faixa da esquerda       |
| `→` / `D`                     | Faixa da direita        |
| `Espaço` / `↑` / `W`          | Salto                   |
| `Ctrl` / `↓` / `S` (segurar)  | Agachamento             |
| `P`                           | Pausa                   |
| `Esc`                         | Voltar / pular tutorial |
| `F3`                          | Modo debug              |
| `F5`                          | Recalibrar              |

### Cores dos obstáculos

| Cor      | Tipo                | O que fazer          |
|----------|---------------------|----------------------|
| Vermelho | Bloco de altura total | Trocar de faixa    |
| Amarelo  | Barreira baixa      | Saltar               |
| Azul     | Barreira alta       | Agachar              |

---

## Modos

**Endless** — clicar em *Jogar* começa imediatamente. A dificuldade e a
velocidade sobem com a distância até as 3 vidas acabarem.

**Fases** — 10 fases em progressão linear, alternando dois objetivos:

- **Distância**: chegar à marca com pelo menos uma vida;
- **Tempo**: sobreviver até o cronômetro zerar com pelo menos uma vida.

Vencer uma fase desbloqueia a próxima.

**Tutorial** — jogável. Ao se aproximar de cada obstáculo o jogo **congela**,
mostra a instrução e só continua quando você faz o movimento certo. Pode
ser pulado (`Esc`) e repetido pelo menu a qualquer momento.

---

## Vidas, score e combo

- 3 vidas por partida; a terceira colisão encerra a partida.
- Após cada colisão há um curto período de invulnerabilidade.
- O score soma distância percorrida e obstáculos desviados.
- Desvios consecutivos aumentam o multiplicador (até 8x); uma colisão —
  ou vários segundos sem desviar de nada — zera o combo.

---

## Perfis, métricas e histórico

Cada perfil guarda nome, peso, altura, idade, sexo, calibração,
configurações, histórico de peso, partidas e progresso nas fases. Excluir
um perfil exige confirmação e apaga também o histórico dele.

Ao fim de cada partida o jogo estima e salva: score, distância, duração,
vidas perdidas, obstáculos atingidos/desviados, saltos, agachamentos,
movimentos laterais, passos, cadência, calorias, velocidade média/máxima,
melhor combo e ocorrências de perda de tracking.

O **Histórico** lista todas as partidas individualmente (com exclusão
individual), permite filtrar por período e modo e mostra gráficos de score,
distância, duração, calorias, passos, cadência, atividade diária e peso.

> **Calorias e passos são estimativas**, calculadas a partir do seu peso,
> altura, idade, sexo, duração e intensidade da sessão. **Não são medições
> médicas** e não devem ser usadas para decisões de saúde.

---

## Onde ficam meus dados

Tudo é local:

```
%LOCALAPPDATA%\BodyDash\
├── bodydash.sqlite3     perfis, partidas, histórico de peso
├── settings.json             configurações globais (+ settings.json.bak)
├── backups\                  cópias automáticas do banco (5 mais recentes)
├── charts\                   gráficos gerados para a tela de histórico
├── sfx\                      efeitos sonoros gerados na primeira execução
└── logs\                     bodydash.log (rotativo)
```

Veja [PRIVACY.md](PRIVACY.md) para os detalhes.

---

## Requisitos

|                | Mínimo                          | Recomendado (referência de teste) |
|----------------|---------------------------------|-----------------------------------|
| Sistema        | Windows 10 64 bits              | Windows 11 64 bits                |
| CPU            | 4 núcleos                       | Ryzen 7 5800H ou equivalente      |
| GPU            | qualquer com OpenGL 3.2         | GTX 1650 4 GB                     |
| RAM            | 8 GB                            | 16 GB+                            |
| Webcam         | qualquer, 640×480 @ 30 fps      | 720p @ 30 fps                     |
| Espaço em disco| 1,5 GB                          | —                                 |

---

## Problemas?

Comece por `scripts\diagnose.bat` (ou `BodyDash.exe --diagnose`) e veja
[TROUBLESHOOTING.md](TROUBLESHOOTING.md).

## Documentação

| Arquivo | Conteúdo |
|---------|----------|
| [ARCHITECTURE.md](ARCHITECTURE.md) | decisões técnicas, módulos e fluxo de dados |
| [DEVELOPMENT.md](DEVELOPMENT.md)   | como rodar, depurar e estender o jogo |
| [TESTING.md](TESTING.md)           | estratégia de testes e como rodá-los |
| [BUILD.md](BUILD.md)               | como gerar a build Windows |
| [TROUBLESHOOTING.md](TROUBLESHOOTING.md) | problemas comuns |
| [PRIVACY.md](PRIVACY.md)           | o que é coletado (nada) e onde fica |
| [CHANGELOG.md](CHANGELOG.md)       | histórico de versões |
