# Testes

```bash
pytest                          # suíte completa (~200 testes, ~25 s)
pytest tests/test_solver.py -v  # um arquivo
pytest -k "tutorial or combo"   # por nome
pytest --cov=bodydash --cov-report=term-missing
python -m bodydash.tools.smoke      # ponta a ponta, aplicação real
python -m bodydash.tools.simulate --seeds 20 --distance 5000
```

Nenhum teste precisa de webcam, tela, GPU ou internet.

## Como a suíte está organizada

| Arquivo | Cobre |
|---|---|
| `test_player.py` | faixas, permanência na faixa, limites da pista, arco do salto, agachamento e liberação antecipada, vidas, invulnerabilidade, Game Over |
| `test_collision.py` | cada tipo de obstáculo contra cada postura, troca de faixa pela metade, antes/depois do obstáculo, não bater duas vezes |
| `test_solver.py` | trecho livre, três faixas bloqueadas (impossível), passagem única, parede vertical, obstáculo perto demais, paredes juntas demais, efeito da velocidade, estado de entrada, faixas de saída |
| `test_generation.py` | biblioteca inteira vencível na velocidade máxima, nenhuma parede totalmente bloqueada, **pista inteira provada de ponta a ponta**, densidade cresce com a dificuldade, determinismo por *seed*, zero *fallbacks* |
| `test_score_metrics.py` | pontos por distância e desvio, combo e multiplicador, teto, decaimento, reset ao bater; calorias plausíveis e sensíveis a massa e intensidade, passos detectados vs estimados, cadência sempre humana |
| `test_session.py` | Endless começa direto, aceleração e teto, três colisões encerram, pausa congela, eventos chegam ao jogador, perda e recuperação de tracking, fases de distância e de tempo, fase não vence sem vidas |
| `test_tutorial.py` | congela e espera, movimento certo libera, movimento errado não, jogador atento não toma dano, todas as habilidades ensinadas, passos informativos avançam sozinhos, pode ser pulado e repetido, nunca termina em Game Over |
| `test_pose.py` | extração de grandezas, tornozelos ausentes, calibração rápida e completa, ida e volta em dicionário, cada movimento detectado **uma vez**, robustez a ruído nos landmarks, corrida não vira salto, parado não gera nada, perda e recuperação de tracking, quadro ausente ≠ perda, inversão lateral |
| `test_persistence.py` | CRUD de perfis, nomes duplicados/vazios, valores fora de faixa, calibração persistida, JSON corrompido, histórico de peso, exclusão com confirmação, filtros de partidas, totais e recordes, **migração de um banco v1**, schema futuro recusado, backup, **recuperação de banco corrompido**, dados sobrevivem a fechar e reabrir |
| `test_config_audio_charts.py` | settings ida e volta, clamps, JSON corrompido cai no `.bak`, chaves desconhecidas ignoradas; geração e cache dos efeitos sonoros; gráficos com e sem histórico |
| `test_integration.py` | **o autopilot limpa 3 km sem tomar dano em 6 seeds**, sobrevive na velocidade máxima com o bônus de corrida, **vence as 10 fases da campanha**, jogador passivo perde, zero *fallbacks* em 5 km, métricas de uma partida completa são coerentes |

## As duas ferramentas que sustentam o resto

### `tools/simulate.py` — o autopilot

Um bot (`diagnostics/autopilot.py`) que joga usando **apenas os eventos
públicos de movimento**, como um jogador. Se ele consegue atravessar
quilômetros sem perder vida, então gerador, colisão, máquina de estados e
provador concordam entre si. Se passa a tomar dano, alguma dessas quatro
peças discorda das outras.

Foi assim que apareceram três bugs reais que testes unitários não pegariam:

1. trechos validados isoladamente ficavam injustos quando encadeados;
2. o provador subestimava quanto tempo o jogador fica comprometido depois
   de um agachamento;
3. o bônus experimental de corrida podia ultrapassar a velocidade na qual
   os obstáculos tinham sido provados.

Resultado atual: **0 de 20 seeds com dano em 8 km cada**, taxa de rejeição
do gerador ~13%, zero *fallbacks*.

### `tools/smoke.py` — ponta a ponta

Constrói o `BodyDashApp` de verdade (renderizando *offscreen*, com um
`PoseProvider` sintético) e percorre o critério de MVP do PRD:

```
perfil → calibração → tutorial → Endless → movimentos pela câmera →
obstáculos → vidas/Game Over → fase de distância → fase de tempo →
resultados → histórico + gráficos → fechar e reabrir sem perder dados →
recalibração
```

São 32 verificações. Foi o *smoke* que revelou que o reconhecedor tratava
"nenhum quadro novo neste *tick* de render" como perda de tracking — um bug
que só aparece quando o laço de render roda mais rápido que a câmera, isto
é, sempre, na vida real.

## O que **não** é coberto automaticamente

Precisa de hardware e de um humano:

- abertura da webcam e enumeração real (`--list-cameras`);
- precisão do MediaPipe com pessoas, roupas e iluminação reais;
- se os limiares *parecem certos* para um corpo de verdade;
- desempenho na GPU alvo;
- áudio saindo pelos alto-falantes;
- tela cheia, múltiplos monitores, DPI.

Veja o roteiro de teste manual em TROUBLESHOOTING.md.

## CI sugerido

```bash
pip install -r requirements-dev.txt && pip install -e .
pytest -q
python -m bodydash.tools.simulate --seeds 12 --distance 5000
python -m bodydash.tools.smoke
python -m bodydash --headless --no-pose --smoke-frames 300
```

Todos retornam código de saída diferente de zero em caso de falha.
