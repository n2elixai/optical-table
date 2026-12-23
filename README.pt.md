[English](README.md) | [Türkçe](README.tr.md) | [简体中文](README.zh.md) | [हिन्दी](README.hi.md) | [Español](README.es.md) | [العربية](README.ar.md) | [Français](README.fr.md) | [বাংলা](README.bn.md) | **Português** | [Bahasa Indonesia](README.id.md) | [Deutsch](README.de.md) | [日本語](README.ja.md) | [License](LICENSE)

# Mesa óptica

Um complemento gratuito para o Blender: monte seu sistema óptico em uma mesa virtual e veja para onde a luz vai antes de tocar no real. Lasers, lentes, espelhos, redes de difração, interferência e difração, em dimensões reais, em 3D, ao vivo e em 12 idiomas.

![Mesa óptica](docs/images/cover.jpg)

> **Versão de teste.** Procuramos pessoas que trabalham com óptica para experimentá-lo antes da primeira versão completa. Faça o [teste de 10 minutos](docs/TRIAL.md) (em inglês) e [conte o resultado](https://github.com/n2elixai/optical-table/issues/new/choose), mesmo que tudo funcione. O que mais ajuda são relatos de Windows e Linux e comparações com uma montagem real.

| | |
|---|---|
| ![Interferência](docs/images/interferometer.png) Interferência | ![Difração](docs/images/diffraction.png) Difração |
| ![Câmera e medidor de potência](docs/images/spectrometer.png) Câmera e medidor de potência | ![Planta de montagem para imprimir](docs/images/layout-plan.png) Planta de montagem para imprimir |

**Testado com:** Blender 4.2 LTS e 5.3 no macOS. No Windows e no Linux foram executados apenas testes automáticos; ninguém olhou a janela nesses sistemas ainda. Os resultados foram comparados com fórmulas de livros e com [24 sistemas da literatura](literature/COMPARISON.md) (em inglês). Ainda falta a comparação com uma montagem medida.

## Instalação

1. Baixe `optical_table-0.12.0.zip` na [página de versões](https://github.com/n2elixai/optical-table/releases). Não descompacte.
2. No Blender: Edit > Preferences > Get Extensions > seta no canto superior direito > **Install from Disk** e escolha o arquivo.
3. Pressione **N** na vista 3D e abra a aba **Optics**. Escolha o idioma na lista com o ícone de globo, no topo.

## Primeiros passos

1. Clique em **Nova mesa óptica** e escolha uma mesa vazia ou um exemplo, como **Espelho + lente**.
2. Adicione um componente: ele vai para o furo mais próximo do cursor 3D.
3. Mova com **G** e gire com **R Z**; os raios são atualizados na hora. **Ajustar aos furos** alinha a peça à grade de 25 mm.
4. Digite as medidas da folha de dados. Não use a escala (S).
5. Em **Resultados** você vê a posição, o tamanho do ponto, a potência e o percurso na tela.

Manual completo: [English](README.md) · [Türkçe](README.tr.md)

## O que não está incluído

- Difração nas bordas de lentes e espelhos; somente a íris difrata.
- Ângulos de difração muito grandes: o cálculo é paraxial.
- Franjas causadas por aberrações das lentes.
- Absorção dentro do vidro.

Esta tradução ainda não foi revisada por falantes nativos. [Sugerir uma correção](https://github.com/n2elixai/optical-table/issues/new/choose).

## Licença

GPL-3.0-or-later, veja [LICENSE](LICENSE). Os dados de vidros incluídos são CC0 (refractiveindex.info). O complemento não tem vínculo com o Blender nem com fabricantes de componentes.
