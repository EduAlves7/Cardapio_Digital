DROP TABLE IF EXISTS itens_pedido;
DROP TABLE IF EXISTS pedidos;
DROP TABLE IF EXISTS produtos;
DROP TABLE IF EXISTS usuarios;

CREATE TABLE usuarios (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    hash TEXT NOT NULL
);

CREATE TABLE produtos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nome TEXT NOT NULL,
    descricao TEXT NOT NULL,
    categoria TEXT NOT NULL,
    preco TEXT NOT NULL,
    disponivel TEXT NOT NULL DEFAULT 1 
);

CREATE TABLE pedidos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    mesa INTEGER NOT NULL,
    observacao TEXT,
    status TEXT NOT NULL DEFAULT 'Pendente',
    total REAL NOT NULL,
    criado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE itens_pedido (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pedido_id INTEGER NOT NULL,
    produto_id INTEGER NOT NULL,
    quantidade INTEGER NOT NULL,
    preco_unitario REAL NOT NULL,
    FOREIGN KEY (pedido_id) REFERENCES pedidos(id),
    FOREIGN KEY (produto_id) REFERENCES produto(id)
);


INSERT INTO produtos (nome, descricao, categoria, preco, disponivel) VALUES
('X-Burger Clássico', 'Pão brioche, hambúrguer artesanal 150g, queijo prato e maionese da casa.', 'Lanches', 24.90, 1),
('X-Salada Especial', 'Pão brioche, hambúrguer 150g, queijo, alface americana, tomate e cebola roxa.', 'Lanches', 27.50, 1),
('Batata Frita Média', 'Porção crocante de 250g com sal e páprica.', 'Acompanhamentos', 14.00, 1),
('Refrigerante Lata', 'Coca-Cola, Guaraná ou Sprite (350ml).', 'Bebidas', 6.50, 1),
('Suco Natural de Laranja', 'Copo de 400ml feito na hora.', 'Bebidas', 9.00, 1),
('Brownie com Sorvete', 'Brownie de chocolate meio amargo com bola de creme.', 'Sobremesas', 16.00, 1);