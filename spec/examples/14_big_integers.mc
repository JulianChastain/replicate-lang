let rec pow : Int -> Int -> Int =
  /b -> /e -> if e == 0 then 1 else b * pow b (e - 1)
in pow 3 100 - 1
