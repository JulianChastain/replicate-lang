let twice = /f -> /x -> f (f x) in
let rec iter : (Int -> Int) -> Int -> Int -> Int =
  /f -> /n -> /x -> if n == 0 then x else iter f (n - 1) (f x)
in iter (twice (/x -> x + 3)) 5 0
