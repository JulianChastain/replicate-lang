-- Code that never runs is still typechecked.
if True then 1 else (1 + True)
