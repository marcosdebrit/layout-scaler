# Layout Scaler — plugin QGIS

Redimensiona layouts de impressão entre tamanhos de papel e plota vários layouts de uma vez.

## Instalação
QGIS › Complementos › Gerenciar e instalar complementos › **Instalar a partir do ZIP** › escolha
`layout_scaler.zip`. O ícone aparece na barra de ferramentas e no menu Complementos › Layout Scaler.
Dentro do editor de layout: menu **Layout › Redimensionar este layout (Layout Scaler)…**

## Aba Redimensionar
- Converte para A0–A5, Carta, Ofício, Tabloide ou tamanho personalizado (amplia ou reduz).
- Amplia proporcionalmente posição e tamanho dos itens, fontes, legenda, barras de escala,
  tabelas HTML e de atributos, molduras, grades, setas/linhas, formas e a **simbologia das
  camadas dentro dos mapas** (liga "Travar estilos para as camadas" só no novo layout; camadas do
  projeto e layout de origem não mudam).
- Arredonda a escala de cada mapa (mais próxima, para cima ou exata) com N algarismos
  significativos — ex.: 1:40.000 em A3 → 1:14.000 em A0.
- Corrige escalas escritas em texto ("1:40.000") e o nome do papel ("papel A3" → "papel A0").
- Proporção diferente (ex.: A3 → Carta): usa o maior fator que cabe e centraliza.
- Saída: novo layout no Gerenciador (nome com o papel trocado, ex. `..._A3` → `..._A0`) e/ou PDF:
  - *Exportar o layout criado*: o PDF reflete o layout A0, inclusive edições feitas depois.
  - *Ampliar a página original*: renderiza a página de origem direto no papel final (idêntico ao original).
- O relatório lista escalas, textos alterados e avisos (visibilidade por escala que muda,
  simbologia por expressão, rótulos HTML, atlas).

## Aba Plotar
- Arraste layouts para a **fila de plotagem** (ou dois cliques / botões). A ordem da fila é a ordem
  de saída. Del remove da fila; arrastar de volta também remove.
- PDF e/ou PNG, com a resolução de cada layout ou uma fixa; PNG recortado ao conteúdo; atlas
  ativo gera o atlas inteiro.
- **PDF único**: junta todos os layouts da fila em um só arquivo, cada página no seu tamanho.

## Processamento
Caixa de Ferramentas › Layout Scaler › *Redimensionar layout para outro papel* e
*Exportar layout (PDF/PNG)*. Ambos funcionam em **Executar como processo em lote** e em modelos.

## Limitações conhecidas
- Tamanhos definidos por expressão (simbologia/rótulos) não são ampliados.
- Rótulos em modo HTML: tamanhos escritos no HTML/CSS não mudam (as tabelas HTML mudam).
- Regras/visibilidade por escala podem mudar porque a escala do mapa muda — veja os avisos.
- Mudanças posteriores na simbologia das camadas não chegam ao layout novo (estilos travados):
  rode de novo com "Substituir" marcado.

Licença GPL v2 ou posterior.
