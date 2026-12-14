return {
	{ -- Highlight, edit, and navigate code
		"nvim-treesitter/nvim-treesitter",
		branch = "main",
		lazy = false,
		build = ":TSUpdate",
		config = function()
			local ts = require "nvim-treesitter"
			ts.setup {}

			local ensure_installed = {
				"css",
				"diff",
				"gitignore",
				"html",
				"json",
				"luadoc",
				"markdown",
				"markdown_inline",
				"query",
				"regex",
				"toml",
				"vimdoc",
				"yaml",

				"bash",
				"c",
				"lua",
				"nu",
				"rust",
				"swift",
				"vim",
			}

			local installed = {}
			for _, lang in ipairs(ts.get_installed()) do
				installed[lang] = true
			end
			local missing = vim.tbl_filter(function(lang)
				return not installed[lang]
			end, ensure_installed)
			if #missing > 0 and #vim.api.nvim_list_uis() > 0 then
				ts.install(missing)
			end

			vim.api.nvim_create_autocmd("FileType", {
				group = vim.api.nvim_create_augroup("treesitter-start", { clear = true }),
				callback = function(args)
					local ft = args.match
					if pcall(vim.treesitter.start, args.buf) then
						if ft == "ruby" then
							vim.bo[args.buf].syntax = "on"
						else
							vim.bo[args.buf].indentexpr = "v:lua.require'nvim-treesitter'.indentexpr()"
						end
					end
				end,
			})
		end,
	},
}
