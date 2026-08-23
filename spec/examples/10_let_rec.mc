let rec fib : Int -> Int =
  /n -> if n < 2 then n else fib (n - 1) + fib (n - 2)
in fib 20
