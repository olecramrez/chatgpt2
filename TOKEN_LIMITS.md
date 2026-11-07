# Limites de tokens por modelo

O ChatDIE suporta gerenciamento automatico de tokens por modelo quando a opcao correspondente esta ativada na barra lateral.

## Limites padrao

| Modelo | Janela total | Saida maxima |
|---|---:|---:|
| gpt-5.4 | 1.000.000 | 120.000 |
| deepseek-ai/DeepSeek-V4-Flash | 500.000 | 350.000 |

## Variaveis de ambiente

Voce pode ajustar os limites sem editar o codigo usando estas variaveis no `.env`:

- `CHAT_CGENE_GPT_5_4_CONTEXT_WINDOW_TOKENS`
- `CHAT_CGENE_GPT_5_4_MAX_OUTPUT_TOKENS`
- `CHAT_CGENE_DEEPSEEK_V4_FLASH_CONTEXT_WINDOW_TOKENS`
- `CHAT_CGENE_DEEPSEEK_V4_FLASH_MAX_OUTPUT_TOKENS`

Se nenhuma delas for definida, o sistema usa os limites padrao acima.

## Comportamento

- Checkbox desligado: o Chat mantem o comportamento atual e nao envia limite automatico de saida.
- Checkbox ligado: o Chat calcula antes de cada chamada o maior teto de saida possivel, respeitando a janela total e o maximo do modelo.
- Se a entrada ocupar toda a janela, a requisicao nao e enviada e a interface exibe um aviso.