-- Functions of several arguments are curried.
let add3 = /a -> /b -> /c -> a + b + c in
let add_ten = add3 4 6 in
add_ten 32
