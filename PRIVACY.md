# Privacidade

## Resumo

O BodyDash **não envia nada para lugar nenhum**. Não há conta, login,
telemetria, analytics, crash reporting remoto nem qualquer conexão de rede
durante o jogo.

## A imagem da câmera

- É capturada, processada em memória e **descartada** no quadro seguinte.
- **Nunca é gravada em disco.** O jogo não tem função de gravar vídeo ou
  foto, nem em modo debug.
- **Nunca sai do computador.** A estimativa de pose (MediaPipe) roda
  localmente, na CPU, com os pesos embutidos no próprio programa.
- No modo debug (`F3`) uma miniatura da câmera aparece na tela, apenas em
  memória, para você conferir o enquadramento. Ela some ao desligar o modo.

O que sobrevive a um quadro são **coordenadas normalizadas de 33 pontos** do
corpo, usadas para decidir se você deu um passo, pulou ou agachou — e mesmo
essas não são gravadas: só os *eventos* resultantes chegam ao jogo.

## O que é gravado no seu computador

Tudo fica em `%LOCALAPPDATA%\BodyDash\`:

| Caminho | Conteúdo |
|---|---|
| `bodydash.sqlite3` | perfis (nome/apelido, peso, altura, idade, sexo), calibração, histórico de peso, partidas e progresso |
| `settings.json` (+ `.bak`) | configurações do jogo |
| `backups\` | as 5 cópias mais recentes do banco |
| `charts\` | PNGs dos gráficos do histórico |
| `sfx\` | efeitos sonoros gerados na primeira execução |
| `logs\bodydash.log` | log técnico rotativo |

A **calibração** guarda medidas do seu corpo *na imagem* (largura dos
ombros, comprimento do tronco, posição neutra) já normalizadas — não é uma
foto nem um modelo 3D, e não permite reconstruir sua aparência.

O **log** registra eventos técnicos (câmera aberta, resolução, erros,
migrações). Não contém imagem nem landmarks.

## Dados de saúde

Peso, altura, idade e sexo são pedidos **só** para estimar calorias e
passos. Ficam no seu computador e não são compartilhados.

> **As calorias e os passos são estimativas grosseiras**, derivadas de um
> modelo MET simples e da intensidade da sessão. **Não são medições
> médicas.** Não use esses números para decisões de saúde, dieta ou
> tratamento.

## Como apagar seus dados

- **Um perfil**: Configurações → Excluir perfil (pede confirmação). Apaga
  também todas as partidas e o histórico de peso dele.
- **O histórico**: Histórico → Apagar tudo (pede confirmação).
- **Uma partida**: botão `X` ao lado dela no Histórico.
- **Tudo**: apague a pasta `%LOCALAPPDATA%\BodyDash\`.

## Rede

O executável distribuído não faz nenhuma requisição de rede. As únicas
situações em que algo é baixado acontecem **fora do jogo**, na máquina de
quem desenvolve:

- `pip install` das dependências;
- `scripts/fetch_model.py`, e só se você optar por uma versão de MediaPipe
  que não embute os pesos (veja BUILD.md).

## Menores de idade

Não há verificação de idade nem coleta pensada em menores — não há coleta
nenhuma. O campo de idade serve apenas à estimativa de calorias.
