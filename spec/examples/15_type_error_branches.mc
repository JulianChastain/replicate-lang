-- Both branches of an if must have the same type.
let f = /x -> if x < 0 then 0 - x else x == 0 in f 5
