package main

import (
	"go/ast"
	"go/token"
	"sort"
)

// Package initialization runs every init function and package variable
// initializer. What it writes is state a move must carry the writer of: a
// variable that is moved without it starts with another value in the
// destination.
//
// A write is an assignment, an increment, a send or a range assignment to a
// variable of the package, to an element or field of it, or through it; its
// address given to a call; delete, clear, copy or close on it; and a method
// called on it as a statement. Calls of functions and methods of the package
// are followed. A function literal is read where it is called in place. A call
// through a function value or an interface and a write through a local alias
// are not followed.

// initNames answers which declaration of the package under analysis an
// identifier or a called expression stands for.
type initNames struct {
	variable func(*ast.Ident) (string, bool)
	callee   func(ast.Expr) (string, bool)
}

type effects struct {
	writes map[string]bool
	calls  map[string]bool
}

// initRoot is one initialization: an init function, or a package variable
// specification with initializers, whose declared names are in Names.
type initRoot struct {
	file  string
	names []string
	node  ast.Node
}

func rootIdent(expr ast.Expr) *ast.Ident {
	for {
		switch item := expr.(type) {
		case *ast.ParenExpr:
			expr = item.X
		case *ast.StarExpr:
			expr = item.X
		case *ast.SelectorExpr:
			expr = item.X
		case *ast.IndexExpr:
			expr = item.X
		case *ast.IndexListExpr:
			expr = item.X
		case *ast.SliceExpr:
			expr = item.X
		case *ast.Ident:
			return item
		default:
			return nil
		}
	}
}

func effectsOf(node ast.Node, names initNames) effects {
	out := effects{writes: map[string]bool{}, calls: map[string]bool{}}
	write := func(expr ast.Expr) {
		if expr == nil {
			return
		}
		if id := rootIdent(expr); id != nil {
			if found, ok := names.variable(id); ok {
				out.writes[found] = true
			}
		}
	}
	invoked := map[*ast.FuncLit]bool{}
	statement := func(call *ast.CallExpr) {
		if selector, ok := unparen(call.Fun).(*ast.SelectorExpr); ok {
			write(selector.X)
		}
	}
	ast.Inspect(node, func(item ast.Node) bool {
		switch current := item.(type) {
		case *ast.FuncLit:
			return invoked[current]
		case *ast.AssignStmt:
			for _, target := range current.Lhs {
				write(target)
			}
		case *ast.IncDecStmt:
			write(current.X)
		case *ast.SendStmt:
			write(current.Chan)
		case *ast.RangeStmt:
			if current.Tok == token.ASSIGN {
				write(current.Key)
				write(current.Value)
			}
		case *ast.ExprStmt:
			if call, ok := unparen(current.X).(*ast.CallExpr); ok {
				statement(call)
			}
		case *ast.DeferStmt:
			statement(current.Call)
		case *ast.GoStmt:
			statement(current.Call)
		case *ast.CallExpr:
			fun := unparen(current.Fun)
			if literal, ok := fun.(*ast.FuncLit); ok {
				invoked[literal] = true
			}
			if id, ok := fun.(*ast.Ident); ok && len(current.Args) > 0 {
				switch id.Name {
				case "delete", "clear", "copy", "close":
					if _, declared := names.callee(id); !declared {
						write(current.Args[0])
					}
				}
			}
			for _, argument := range current.Args {
				if address, ok := unparen(argument).(*ast.UnaryExpr); ok && address.Op == token.AND {
					write(address.X)
				}
			}
			if found, ok := names.callee(fun); ok {
				out.calls[found] = true
			}
		}
		return true
	})
	return out
}

// packageRoots lists the initializations of the files that are not tests.
func packageRoots(files []*ast.File, name func(*ast.File) string, test func(string) bool) []initRoot {
	var roots []initRoot
	for _, file := range files {
		rel := name(file)
		if test(rel) {
			continue
		}
		for _, decl := range file.Decls {
			switch item := decl.(type) {
			case *ast.FuncDecl:
				if item.Name.Name == "init" && item.Recv == nil && item.Body != nil {
					roots = append(roots, initRoot{file: rel, node: item.Body})
				}
			case *ast.GenDecl:
				if item.Tok != token.VAR {
					continue
				}
				for _, spec := range item.Specs {
					value, ok := spec.(*ast.ValueSpec)
					if !ok || len(value.Values) == 0 {
						continue
					}
					root := initRoot{file: rel, node: value}
					for _, declared := range value.Names {
						root.names = append(root.names, declared.Name)
					}
					roots = append(roots, root)
				}
			}
		}
	}
	return roots
}

// reachedWrites is what an initialization writes, itself or through the
// functions of the package it calls.
func reachedWrites(root ast.Node, functions map[string]effects, names initNames) []string {
	first := effectsOf(root, names)
	writes := map[string]bool{}
	visited := map[string]bool{}
	var pending []string
	take := func(found effects) {
		for written := range found.writes {
			writes[written] = true
		}
		for called := range found.calls {
			if !visited[called] {
				visited[called] = true
				pending = append(pending, called)
			}
		}
	}
	take(first)
	for len(pending) > 0 {
		called := pending[len(pending)-1]
		pending = pending[:len(pending)-1]
		take(functions[called])
	}
	out := make([]string, 0, len(writes))
	for written := range writes {
		out = append(out, written)
	}
	sort.Strings(out)
	return out
}
