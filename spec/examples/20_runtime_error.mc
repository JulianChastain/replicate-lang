let safe_div = /a -> /b -> if b == 0 then 0 else a // b in
let x = safe_div 10 0 in
x + 10 % (x - x)
