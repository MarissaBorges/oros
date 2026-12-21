# EVT-03 — roteiro assistido de fullscreen e blackout visual

Este roteiro não executa DPMS, muda modos de vídeo, desconecta saídas ou reinicia Hyprland. A inspeção é somente leitura e deve ser acompanhada pelo operador. EVT-03 continua aberta até validação física assistida.

## Evidência estática já verificada

- `PresentationWindow.open` consulta `hyprctl -j monitors`; a janela Chrome consulta `hyprctl -j clients` durante o posicionamento.
- As únicas dispatches Hyprland da abertura são mover a janela para a saída escolhida e, com fullscreen habilitado na Config, marcar essa janela como fullscreen.
- O launcher não escreve resolução, taxa, escala, profundidade de cor, HDR ou DPMS. O antigo fluxo chamava `dpms disable` nas saídas secundárias e `dpms enable` na limpeza/guarda; esses comandos foram removidos.
- Blackout é uma janela Chrome de aplicação, em perfil descartável independente, com página `data:` preta e fullscreen na saída secundária ativa. A janela principal e o blackout usam grupos de processos separados; guardas independentes encerram as superfícies quando o backend ou a janela principal terminam.
- Chrome usa `--app` e `--ozone-platform=wayland`, sem flags de profundidade/HDR, sem perfil do usuário e sem comando de configuração gráfica.
- Testes automatizados exercitam inicialização simulada, escopo da seleção de saída e remoção das janelas pelos guardas; não exercitam vídeo físico.

## Recuperação independente

Não é necessário alterar DPMS para remover uma superfície órfã. Em um terminal TTY ou outra sessão, localize somente o grupo com perfil `oros-blackout`:

```sh
ps -eo pid,pgid,args | rg -- '--user-data-dir=.*/oros-blackout-'
```

Confirme visualmente que a linha é a janela preta do OROS; encerre o grupo mostrado, sem usar o PID/PGID das outras janelas Chrome:

```sh
kill -TERM -- -PGID_CONFIRMADO
```

Se algum monitor estiver de fato com `dpmsStatus` inativo por uma ocorrência anterior, anote a saída e a sessão Hyprland; use `hyprctl monitors -j` e, somente como recuperação, envie `dpms enable` para essa saída. Não use esse comando como etapa de teste.

## Pré-condições

- Desmarcar/marcar **Blackout visual no monitor secundário** em Config, conforme o caso; o controle existente mantém o valor salvo e agora não suspende saída.
- Anotar `hyprctl -j monitors` e `hyprctl -j clients` antes; registrar nome, posição, resolução, refresh rate, DPMS e janelas Chrome abertas.
- Confirmar que o Chrome pessoal está em outra janela/perfil e não será usado pelo launcher, que cria perfis temporários.
- Deixar aberto um terminal independente e manter disponível o procedimento acima.
- Não prosseguir se qualquer saída estiver inativa, se a opção de fullscreen estiver desligada ou se a recuperação não estiver acessível.

## Casos assistidos

| Caso | Ação | Aceite |
| --- | --- | --- |
| Sem blackout | Abrir apresentação com a opção desligada | Só a janela de apresentação abre; saídas e demais janelas continuam ativas |
| Fullscreen principal | Abrir com fullscreen habilitado | Chrome app sem barra do navegador; janela cobre o viewport, sem scrollbar externa/corte dos controles |
| Blackout secundário | Habilitar opção e abrir apresentação | Saída secundária mostra preto uniforme; `dpmsStatus`, resolução, refresh e posição permanecem iguais e ativos |
| Sinal de vídeo | Observar início e fim do blackout | Sem perda/reconexão do sinal ou aviso de profundidade de cor; registrar qualquer OSD, horário e logs |
| Encerramento normal | Fechar apresentação | Superfície preta some; desktop anterior reaparece sem mudança de modo |
| Cancelamento | Cancelar execução e fechar apresentação | Superfície preta some e controles voltam a responder |
| Chrome principal encerrado | Encerrar apenas o grupo de processos da apresentação | Guardas removem o blackout; outras sessões Chrome permanecem intactas |
| Backend/launcher encerrado | Em ensaio combinado, parar apenas processo OROS de teste | Guarda independente remove as superfícies sem tocar na configuração física |
| Continuidade | Executar duas apresentações na mesma janela dedicada | A segunda substitui a primeira sem retorno ao dashboard |

Depois de cada caso, comparar o JSON de monitores com o registro inicial e observar as janelas Chrome. Evidências necessárias: captura dos dois monitores, timestamps, saída antes/depois de `hyprctl -j monitors`, lista de clientes e logs do launcher/guard. Não repetir qualquer caso que faça o sinal piscar ou exiba aviso de 10 bits; interromper e coletar evidências.

Nenhum teste físico foi executado nesta correção. Não há confirmação ainda de ausência de interrupção perceptível, de aparência do blackout nos dois monitores, nem de remoção visual em falha real do Chrome/backend.
