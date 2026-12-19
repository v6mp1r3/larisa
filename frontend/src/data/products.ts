export interface ProductItem {
  id: string;
  tag: string;
  title: string;
  big: string;
  unit: string;
  text: string;
  ask: string;
}

export const PRODUCTS: ProductItem[] = [
  {
    id: 'credite',
    tag: 'Credite',
    title: 'Credit Simplu',
    big: '9,8%',
    unit: 'dobândă fixă',
    text: 'Aprobare rapidă online, fără drumuri la sucursală.',
    ask: 'Îmi trebuie un credit fără spravcă de salariu',
  },
  {
    id: 'carduri',
    tag: 'Carduri',
    title: 'Card Nistru',
    big: '0 MDL',
    unit: 'administrare',
    text: 'Administrare gratuită și cashback local instant.',
    ask: 'Cum fac rost de un card Nistru?',
  },
  {
    id: 'depozite',
    tag: 'Depozite',
    title: 'Depozit Tezaur',
    big: '7,25%',
    unit: 'dobândă anuală',
    text: 'Economii sigure, cu dobânda plătită lunar.',
    ask: 'Ce dobândă am la Depozit Tezaur?',
  },
  {
    id: 'plati',
    tag: 'Plăți',
    title: 'Plăți și transferuri',
    big: '0 MDL',
    unit: 'între conturi Nistru Banca',
    text: 'Facturi, transferuri și plăți recurente într-un singur loc.',
    ask: 'Cât costă un transfer între conturi?',
  },
];
