package main

// The whole-file closure reads the files of one donor package from their
// syntax only. It needs two facts that text matching cannot give: which
// identifiers are bound inside a function, so that they are not a use of a
// package declaration of the same name, and what package initialization
// writes.

import (
	"go/ast"
	"go/parser"
	"go/token"
	"sort"
	"strings"
	"unicode/utf8"
)

type outFileInit struct {
	File   string   `json:"file"`
	Writes []string `json:"writes"`
}

type filesOutput struct {
	// Locals holds, per file, the character offsets of the identifiers that
	// stand for a binding inside a function.
	Locals map[string][]int `json:"locals"`
	Inits  []outFileInit    `json:"inits"`
}

// locals reports the identifiers of a file that stand for a parameter,
// receiver, result, type parameter, label or local declaration, as the
// parser's scopes bind them. A field name is not one of them.
func locals(file *ast.File) map[*ast.Ident]bool {
	packageLevel := map[token.Pos]bool{}
	fields := map[*ast.Ident]bool{}
	for _, decl := range file.Decls {
		switch item := decl.(type) {
		case *ast.FuncDecl:
			packageLevel[item.Name.Pos()] = true
		case *ast.GenDecl:
			for _, spec := range item.Specs {
				switch declared := spec.(type) {
				case *ast.TypeSpec:
					packageLevel[declared.Name.Pos()] = true
				case *ast.ValueSpec:
					for _, name := range declared.Names {
						packageLevel[name.Pos()] = true
					}
				}
			}
		}
	}
	members := func(list *ast.FieldList) {
		if list == nil {
			return
		}
		for _, field := range list.List {
			for _, name := range field.Names {
				fields[name] = true
			}
		}
	}
	ast.Inspect(file, func(node ast.Node) bool {
		switch item := node.(type) {
		case *ast.StructType:
			members(item.Fields)
		case *ast.InterfaceType:
			members(item.Methods)
		}
		return true
	})
	out := map[*ast.Ident]bool{}
	ast.Inspect(file, func(node ast.Node) bool {
		id, ok := node.(*ast.Ident)
		if !ok || id.Obj == nil || fields[id] {
			return true
		}
		if at := id.Obj.Pos(); at.IsValid() && !packageLevel[at] {
			out[id] = true
		}
		return true
	})
	return out
}

func runFiles(in input) filesOutput {
	out := filesOutput{Locals: map[string][]int{}, Inits: []outFileInit{}}
	names := make([]string, 0, len(in.Files))
	for rel := range in.Files {
		names = append(names, rel)
	}
	sort.Strings(names)
	fset := token.NewFileSet()
	var files []*ast.File
	bound := map[*ast.Ident]bool{}
	for _, rel := range names {
		// A file that does not parse completely gives the facts of the part
		// that does; what is missing stays a use of a package declaration.
		parsed, _ := parser.ParseFile(fset, rel, in.Files[rel], 0)
		if parsed == nil {
			continue
		}
		files = append(files, parsed)
		var offsets []int
		for id := range locals(parsed) {
			bound[id] = true
			offset := fset.Position(id.Pos()).Offset
			offsets = append(offsets, utf8.RuneCountInString(in.Files[rel][:offset]))
		}
		sort.Ints(offsets)
		out.Locals[rel] = offsets
	}
	variables, callables := map[string]bool{}, map[string]bool{}
	for _, file := range files {
		for _, decl := range file.Decls {
			switch item := decl.(type) {
			case *ast.FuncDecl:
				if item.Recv == nil {
					callables[item.Name.Name] = true
				}
			case *ast.GenDecl:
				if item.Tok != token.VAR {
					continue
				}
				for _, spec := range item.Specs {
					if value, ok := spec.(*ast.ValueSpec); ok {
						for _, name := range value.Names {
							variables[name.Name] = true
						}
					}
				}
			}
		}
	}
	resolve := initNames{
		variable: func(id *ast.Ident) (string, bool) {
			return id.Name, !bound[id] && variables[id.Name]
		},
		callee: func(expr ast.Expr) (string, bool) {
			id, ok := expr.(*ast.Ident)
			if !ok {
				return "", false
			}
			return id.Name, !bound[id] && callables[id.Name]
		},
	}
	functions := map[string]effects{}
	for _, file := range files {
		for _, decl := range file.Decls {
			if item, ok := decl.(*ast.FuncDecl); ok && item.Recv == nil && item.Body != nil && item.Name.Name != "init" {
				functions[item.Name.Name] = effectsOf(item.Body, resolve)
			}
		}
	}
	moved := map[string]bool{}
	for _, rel := range in.Moved {
		moved[rel] = true
	}
	roots := packageRoots(
		files,
		func(file *ast.File) string { return fset.Position(file.Pos()).Filename },
		func(rel string) bool { return strings.HasSuffix(rel, "_test.go") },
	)
	for _, root := range roots {
		if moved[root.file] {
			continue
		}
		if writes := reachedWrites(root.node, functions, resolve); len(writes) > 0 {
			out.Inits = append(out.Inits, outFileInit{File: root.file, Writes: writes})
		}
	}
	return out
}
